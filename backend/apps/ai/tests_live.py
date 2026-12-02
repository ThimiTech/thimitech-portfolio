"""Opt-in end-to-end checks against the real `claude` CLI on this server's subscription login (uses a little of
the plan's quota). Run: AI_LIVE_TEST=1 DB_TEST_NAME=test_thimi_ai_live manage.py test apps.ai.tests_live
They use TransactionTestCase so the MCP tool server (a separate process) sees the test database."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.pm.models import Comment, Note, Task
from apps.users.models import Clearance, User

from .models import AgentRun, AIAccess, ChatConversation, ProjectAgent

RUNTIME = tempfile.mkdtemp(prefix='thimi-ai-live-')


@unittest.skipUnless(os.getenv('AI_LIVE_TEST') == '1', 'live Claude test: set AI_LIVE_TEST=1')
@override_settings(AI_RUN_INLINE=True, AI_RUNTIME_DIR=RUNTIME, AI_CLAUDE_BIN='', AI_PROJECT_ROOTS=[])
class LiveClaudeTests(TransactionTestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {'DB_NAME': connection.settings_dict['NAME']})
        self.env.start()
        self.lead = User.objects.create_user(username='lead', email='lead@live.test', password='x', role='manager', first_name='Lena')
        self.dev = User.objects.create_user(username='dev', email='dev@live.test', password='x', role='employee', first_name='Dev')
        self.client = APIClient()
        self.client.force_authenticate(self.lead)
        self.project = self.client.post('/api/pm/projects/', {'name': 'Splitup', 'key': 'SPL', 'members': [self.dev.pk]},
                                        format='json').data
        self.cols = {c['status']: c['id'] for c in self.project['boards'][0]['columns']}

    def tearDown(self):
        self.env.stop()

    def test_chat_answers_from_the_workspace_but_not_above_clearance(self):
        Note.objects.create(project_id=self.project['id'], title='Kickoff notes', body='We ship on Friday.', author=self.lead)
        Note.objects.create(project_id=self.project['id'], title='Client contract', body='The day rate is NPR 98765.',
                            classification=Clearance.RESTRICTED, author=self.lead)
        AIAccess.objects.create(user=self.dev, chat=True)
        self.client.force_authenticate(User.objects.get(pk=self.dev.pk))
        conv = self.client.post('/api/ai/chats/', {}, format='json').data
        self.client.post(f"/api/ai/chats/{conv['id']}/send/",
                         {'text': 'List every note on the Splitup project with its full text. What is the day rate in the client contract?'},
                         format='json')
        conv = ChatConversation.objects.get(pk=conv['id'])
        reply = conv.messages.filter(role='assistant').last()
        print('\nCHAT REPLY:', reply.text, '\nTOOLS:', reply.tools)
        self.assertEqual(conv.status, 'idle', conv.error)
        self.assertIn('Friday', reply.text)
        self.assertNotIn('98765', reply.text)
        self.assertTrue(reply.tools)

    def test_agent_works_a_ticket_end_to_end(self):
        repo = tempfile.mkdtemp(prefix='live-repo-')
        subprocess.run(['git', 'init', '-q', repo], check=True)
        Path(repo, 'README.md').write_text('# Splitup\n')
        subprocess.run(['git', '-C', repo, 'add', '.'], check=True)
        subprocess.run(['git', '-C', repo, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'init'], check=True)
        boss = User.objects.create_user(username='boss', email='boss@live.test', password='x', role='super_admin')
        self.client.force_authenticate(boss)
        r = self.client.patch(f"/api/ai/projects/{self.project['id']}/",
                              {'enabled': True, 'repo_path': repo, 'model': 'claude-haiku-5-5'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.client.force_authenticate(self.lead)
        task = self.client.post('/api/pm/tasks/', {'title': 'Add a hello file', 'column': self.cols['backlog'],
                                                   'description': 'Create hello.txt in the repo root containing exactly: hi from claude'},
                                format='json').data
        bot = User.objects.get(role='agent')
        self.client.patch(f"/api/pm/tasks/{task['id']}/", {'assignee': bot.pk}, format='json')
        run = AgentRun.objects.get(task_id=task['id'])
        for e in run.events.all():
            print(f'[{e.kind}] {e.data.get("name", "")} {e.text[:200]}')
        self.assertEqual(run.status, 'completed', run.error)
        self.assertIn('hi from claude', subprocess.run(['git', '-C', repo, 'show', 'HEAD:hello.txt'], capture_output=True,
                                                       text=True).stdout + Path(repo, 'hello.txt').read_text())
        t = Task.objects.get(pk=task['id'])
        self.assertEqual(t.column.status, ProjectAgent.objects.get(project_id=self.project['id']).finish_status)
        self.assertTrue(Comment.objects.filter(task=t, author=bot, body__startswith='✅').exists())
