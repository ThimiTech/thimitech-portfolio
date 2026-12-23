"""Claude: who may use it, that chat reads only what the person may see, and the ticket session flow.
The CLI is replaced by testing/fake_claude.py (same stream-json protocol), so nothing here calls a model."""
import json
import tempfile
from pathlib import Path

from django.test import override_settings
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.pm.models import Comment, Note, Task
from apps.users.models import Clearance, User

from . import mcp
from .models import AgentEvent, AgentRun, AIAccess, ChatConversation

FAKE = str(Path(__file__).parent / 'testing' / 'fake_claude.py')
RUNTIME = tempfile.mkdtemp(prefix='thimi-ai-test-')


@override_settings(AI_CLAUDE_BIN=FAKE, AI_RUN_INLINE=True, AI_RUNTIME_DIR=RUNTIME, AI_PROJECT_ROOTS=[])
class AITestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.boss = User.objects.create_user(username='boss', email='boss@ai.test', password='x', role='super_admin', first_name='Bea')
        cls.lead = User.objects.create_user(username='lead', email='lead@ai.test', password='x', role='manager', first_name='Lena')
        cls.dev = User.objects.create_user(username='dev', email='dev@ai.test', password='x', role='employee', first_name='Dev')
        cls.plain = User.objects.create_user(username='plain', email='plain@ai.test', password='x', role='employee', first_name='Pat')

    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix='repo-')
        self.client.force_authenticate(self.lead)
        self.project = self.client.post('/api/pm/projects/', {'name': 'Splitup', 'key': 'SPL', 'members': [self.dev.pk, self.plain.pk]},
                                        format='json').data
        self.cols = {c['status']: c['id'] for c in self.project['boards'][0]['columns']}
        self.task = self.client.post('/api/pm/tasks/', {'title': 'Add expense split', 'description': 'Split evenly.',
                                                        'column': self.cols['backlog']}, format='json').data
        self.client.force_authenticate(None)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def enable(self):
        r = self.as_(self.boss).patch(f"/api/ai/projects/{self.project['id']}/", {'enabled': True, 'repo_path': self.repo}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        return r.data


class AccessTests(AITestBase):
    def test_chat_needs_a_grant(self):
        self.assertEqual(self.as_(self.dev).get('/api/ai/chats/').status_code, 403)
        self.assertFalse(self.as_(self.dev).get('/api/me/').data['ai']['chat'])
        r = self.as_(self.boss).patch(f'/api/ai/access/{self.dev.pk}/', {'chat': True}, format='json')
        self.assertEqual(r.status_code, 200)
        dev = User.objects.get(pk=self.dev.pk)  # a fresh instance, as each real request loads
        self.assertTrue(self.as_(dev).get('/api/me/').data['ai']['chat'])
        self.assertEqual(self.as_(dev).get('/api/ai/chats/').status_code, 200)

    def test_only_super_admin_grants(self):
        self.assertEqual(self.as_(self.lead).patch(f'/api/ai/access/{self.dev.pk}/', {'chat': True}, format='json').status_code, 403)
        self.assertEqual(self.as_(self.lead).get('/api/ai/access/').status_code, 403)
        rows = self.as_(self.boss).get('/api/ai/access/').data
        self.assertNotIn('agent', {r['role'] for r in rows})  # the bot is not a person to grant

    def test_lead_cannot_set_the_server_path(self):
        r = self.as_(self.lead).patch(f"/api/ai/projects/{self.project['id']}/", {'repo_path': self.repo}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('repo_path', r.data)
        self.enable()
        r = self.as_(self.lead).patch(f"/api/ai/projects/{self.project['id']}/", {'instructions': 'Use pnpm.', 'finish_status': 'review'},
                                      format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_repo_path_must_exist_and_sit_under_the_roots(self):
        r = self.as_(self.boss).patch(f"/api/ai/projects/{self.project['id']}/", {'repo_path': '/no/such/dir'}, format='json')
        self.assertEqual(r.status_code, 400)
        with self.settings(AI_PROJECT_ROOTS=['/srv/elsewhere']):
            r = self.as_(self.boss).patch(f"/api/ai/projects/{self.project['id']}/", {'repo_path': self.repo}, format='json')
            self.assertEqual(r.status_code, 400)

    def test_employee_without_permission_cannot_start_or_see_sessions(self):
        self.enable()
        r = self.as_(self.plain).post('/api/ai/runs/', {'task': self.task['id']}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.as_(self.plain).get('/api/ai/runs/').status_code, 403)
        self.assertFalse(self.as_(self.plain).get(f"/api/ai/tasks/{self.task['id']}/").data['can_start'])


class ChatTests(AITestBase):
    def setUp(self):
        super().setUp()
        AIAccess.objects.create(user=self.dev, chat=True)

    def test_a_turn_streams_into_the_reply(self):
        conv = self.as_(self.dev).post('/api/ai/chats/', {}, format='json').data
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(f"/api/ai/chats/{conv['id']}/send/", {'text': 'How many leave days do I have?'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        detail = self.client.get(f"/api/ai/chats/{conv['id']}/").data
        self.assertEqual(detail['status'], 'idle')
        self.assertEqual([m['role'] for m in detail['messages']], ['user', 'assistant'])
        self.assertEqual(detail['messages'][1]['text'], 'echo: How many leave days do I have?')
        self.assertEqual(detail['messages'][1]['tools'], ['get_task'])
        self.assertTrue(ChatConversation.objects.get(pk=conv['id']).started)

    def test_second_turn_resumes_the_same_session(self):
        log = Path(RUNTIME) / 'args.log'
        conv = self.as_(self.dev).post('/api/ai/chats/', {}, format='json').data
        with self.settings(), self.modify_env(FAKE_CLAUDE_LOG=str(log)):
            for text in ('one', 'two'):
                with self.captureOnCommitCallbacks(execute=True):
                    self.client.post(f"/api/ai/chats/{conv['id']}/send/", {'text': text}, format='json')
        calls = [json.loads(line) for line in log.read_text().splitlines()][-2:]
        session = str(ChatConversation.objects.get(pk=conv['id']).session_id)
        self.assertEqual(calls[0][calls[0].index('--session-id') + 1], session)
        self.assertEqual(calls[1][calls[1].index('--resume') + 1], session)
        for call in calls:  # no built-in tools, only the read-only workspace tools, no API key path
            self.assertEqual(call[call.index('--tools') + 1], '')
            self.assertEqual(call[call.index('--model') + 1], 'claude-haiku-5-5')
            self.assertEqual(call[call.index('--allowedTools') + 1], 'mcp__thimi__search_workspace,mcp__thimi__api_get')

    def test_conversations_are_private(self):
        conv = self.as_(self.dev).post('/api/ai/chats/', {}, format='json').data
        AIAccess.objects.create(user=self.plain, chat=True)
        self.assertEqual(self.as_(self.plain).get(f"/api/ai/chats/{conv['id']}/").status_code, 404)

    def test_tools_see_only_what_the_person_may_see(self):
        secret = Note.objects.create(project_id=self.project['id'], title='Contract terms', body='Rate is 9000',
                                     classification=Clearance.RESTRICTED, author=self.lead)
        claims = {'mode': 'chat', 'user': self.dev.pk}
        text, err = mcp.chat_call(claims, 'api_get', {'path': f'/api/pm/notes/{secret.pk}/'})
        self.assertTrue(err)
        self.assertNotIn('9000', text)
        text, err = mcp.chat_call(claims, 'api_get', {'path': '/api/pm/notes/', 'params': {'project': str(self.project['id'])}})
        self.assertFalse(err)
        self.assertNotIn('Contract terms', text)
        AIAccess.objects.create(user=self.boss)
        text, err = mcp.chat_call({'mode': 'chat', 'user': self.boss.pk}, 'api_get', {'path': f'/api/pm/notes/{secret.pk}/'})
        self.assertFalse(err)
        self.assertIn('9000', text)

    def test_tools_refuse_sensitive_paths_and_revoked_access(self):
        claims = {'mode': 'chat', 'user': self.dev.pk}
        for path in ('/api/token/', '/api/ai/chats/', '/admin/', '/api/../admin/'):
            self.assertTrue(mcp.chat_call(claims, 'api_get', {'path': path})[1], path)
        self.assertIn('HTTP 200', mcp.chat_call(claims, 'api_get', {'path': '/api/me/'})[0])
        AIAccess.objects.filter(user=self.dev).update(chat=False)
        text, err = mcp.chat_call(claims, 'api_get', {'path': '/api/me/'})
        self.assertTrue(err)

    def test_mcp_protocol(self):
        import io
        token = mcp.make_token(mode='chat', user=self.dev.pk)
        lines = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
                 {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                 {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                 {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'api_get', 'arguments': {'path': '/api/me/'}}}]
        out = io.StringIO()
        mcp.serve(token, io.StringIO('\n'.join(json.dumps(x) for x in lines) + '\n'), out)
        replies = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([r['id'] for r in replies], [1, 2, 3])
        self.assertEqual({t['name'] for t in replies[1]['result']['tools']}, {'search_workspace', 'api_get'})
        self.assertIn('dev@ai.test', replies[2]['result']['content'][0]['text'])

    def modify_env(self, **env):
        from unittest import mock
        return mock.patch.dict('os.environ', env)


class AgentTests(AITestBase):
    def test_enabling_adds_claude_to_the_project(self):
        self.enable()
        project = self.as_(self.lead).get(f"/api/pm/projects/{self.project['id']}/").data
        bot = User.objects.get(role='agent')
        self.assertIn(bot.pk, project['members'])
        self.assertFalse(bot.has_usable_password())

    def test_assigning_to_claude_runs_the_ticket(self):
        self.enable()
        bot = User.objects.get(role='agent')
        with self.captureOnCommitCallbacks(execute=True):
            r = self.as_(self.lead).patch(f"/api/pm/tasks/{self.task['id']}/", {'assignee': bot.pk}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        run = AgentRun.objects.get(task_id=self.task['id'])
        self.assertEqual(run.status, 'completed', run.error)
        self.assertEqual(run.triggered_by, self.lead)
        self.assertEqual(Task.objects.get(pk=self.task['id']).column.status, 'active')  # picked up: to do → doing
        kinds = list(run.events.values_list('kind', flat=True))
        for kind in ('prompt', 'tool', 'tool_result', 'text', 'result'):
            self.assertIn(kind, kinds)
        self.assertIn('Add expense split', run.events.get(kind='prompt').text)
        bodies = list(Comment.objects.filter(task_id=self.task['id'], author=bot).values_list('body', flat=True))
        self.assertTrue(bodies[0].startswith('🤖 Claude picked this up'))
        self.assertIn('without marking the ticket finished', bodies[-1])
        self.assertEqual(float(run.cost_usd), 0.0123)
        self.assertTrue(Notification.objects.filter(recipient=self.lead, title__startswith='Claude finished').exists())

    def test_assignment_by_someone_without_permission_does_not_start(self):
        self.enable()
        bot = User.objects.get(role='agent')
        self.as_(self.boss).patch(f"/api/pm/projects/{self.project['id']}/", {'lead': self.lead.pk}, format='json')
        other = User.objects.create_user(username='m2', email='m2@ai.test', password='x', role='manager')
        Task.objects.filter(pk=self.task['id']).update(assignee=None)
        from apps.ai.services import on_task_saved
        task = Task.objects.get(pk=self.task['id'])
        task.assignee = bot
        on_task_saved(task, None, other)
        self.assertFalse(AgentRun.objects.exists())

    def test_board_tools_complete_and_question_flow(self):
        self.enable()
        run = self.as_(self.lead).post('/api/ai/runs/', {'task': self.task['id']}, format='json')
        self.assertEqual(run.status_code, 201, run.data)
        run = AgentRun.objects.get(pk=run.data['id'])
        self.assertEqual(Task.objects.get(pk=self.task['id']).assignee.role, 'agent')
        AgentRun.objects.filter(pk=run.pk).update(status='running')
        claims = {'mode': 'agent', 'run': run.pk}
        self.assertIn('Add expense split', mcp.agent_call(claims, 'get_task', {})[0])
        self.assertFalse(mcp.agent_call(claims, 'update_task', {'labels': ['money'], 'estimate': 3})[1])
        text, err = mcp.agent_call(claims, 'create_subtask', {'title': 'x'})
        self.assertTrue(err)  # a task has no sub-items
        mcp.agent_call(claims, 'ask_question', {'question': 'Round to paisa or rupee?'})
        self.assertTrue(Notification.objects.filter(recipient=self.lead, body__contains='Round to paisa').exists())
        from .runner import conclude
        with self.captureOnCommitCallbacks(execute=True):
            conclude(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.status, 'waiting')
        # the reporter answers on the ticket: the session resumes with the answer and runs again
        with self.captureOnCommitCallbacks(execute=True):
            self.as_(self.lead).post('/api/pm/comments/', {'task': self.task['id'], 'body': 'Rupee.'}, format='json')
        run.refresh_from_db()
        self.assertEqual(run.status, 'completed', run.error)
        self.assertTrue(run.events.filter(kind='message', text='Rupee.', delivered=True).exists())
        self.assertEqual(run.question, '')
        # finishing moves the issue to the project's finish column with the summary
        AgentRun.objects.filter(pk=run.pk).update(status='running')
        text, err = mcp.agent_call(claims, 'complete_task', {'summary': 'Added split. Tests pass.'})
        self.assertFalse(err, text)
        task = Task.objects.get(pk=self.task['id'])
        self.assertEqual((task.column.status, task.labels, task.estimate), ('done', ['money'], 3))
        self.assertTrue(Comment.objects.filter(task=task, body__contains='Added split').exists())

    def test_tools_refuse_once_the_session_ended(self):
        self.enable()
        run = AgentRun.objects.create(project_id=self.project['id'], task_id=self.task['id'], title='t', status='completed')
        self.assertTrue(mcp.agent_call({'mode': 'agent', 'run': run.pk}, 'move_task', {'status': 'done'})[1])

    def test_sessions_visibility_and_messages(self):
        self.enable()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.as_(self.lead).post('/api/ai/runs/', {'project': self.project['id'], 'prompt': 'Upgrade the linter'}, format='json')
        run_id = r.data['id']
        self.assertEqual(self.as_(self.lead).get(f'/api/ai/runs/{run_id}/').data['status'], 'completed')
        AIAccess.objects.create(user=self.dev, agent=True)
        self.assertEqual(len(self.as_(self.dev).get('/api/ai/runs/').data), 1)
        outsider = User.objects.create_user(username='o', email='o@ai.test', password='x', role='employee')
        AIAccess.objects.create(user=outsider, agent=True)
        self.assertEqual(self.as_(outsider).get('/api/ai/runs/').data, [])  # not on the project
        self.assertEqual(self.as_(outsider).get(f'/api/ai/runs/{run_id}/').status_code, 404)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.as_(self.dev).post(f'/api/ai/runs/{run_id}/message/', {'text': 'Also bump prettier'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        detail = self.as_(self.dev).get(f'/api/ai/runs/{run_id}/').data
        self.assertEqual(detail['status'], 'completed')
        self.assertIn('echo: [Message from Dev', [e['text'] for e in detail['events'] if e['kind'] == 'result'][-1])

    def test_overview_reports_the_subscription(self):
        self.enable()
        data = self.as_(self.boss).get('/api/ai/overview/').data
        self.assertTrue(data['cli']['uses_subscription'])
        self.assertEqual(data['cli']['subscription'], 'max')
        self.assertEqual(data['agent']['name'], 'Claude')
        self.assertEqual(self.as_(self.plain).get('/api/ai/overview/').status_code, 403)
        lead_view = self.as_(self.lead).get('/api/ai/overview/').data
        self.assertNotIn('email', lead_view['cli'])


class AgentRoleTests(AITestBase):
    def test_nobody_can_be_given_or_lose_the_agent_role_by_hand(self):
        r = self.as_(self.boss).patch(f'/api/org/people/{self.dev.pk}/', {'role': 'agent'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.enable()
        bot = User.objects.get(role='agent')
        self.assertNotIn(bot.pk, [p['id'] for p in self.as_(self.boss).get('/api/org/people/').data])  # not in the directory


class GitRepoTestBase(AITestBase):
    """A real git repo as the project's checkout."""

    def setUp(self):
        super().setUp()
        import subprocess
        self.worktrees = tempfile.mkdtemp(prefix='wt-')
        for args in (['init', '-q', '-b', 'main'], ['config', 'user.email', 't@t.test'], ['config', 'user.name', 'T']):
            subprocess.run(['git', '-C', self.repo, *args], check=True)
        Path(self.repo, 'README.md').write_text('hello\n')
        subprocess.run(['git', '-C', self.repo, 'add', '.'], check=True)
        subprocess.run(['git', '-C', self.repo, 'commit', '-qm', 'init'], check=True)

    def journal(self):
        path = Path(self.repo, '.git', 'agents', 'journal.jsonl')
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


class WorkspaceTests(GitRepoTestBase):
    """Sessions on a git repo each get their own worktree, and share one journal (the server-projects skill's format)."""

    def test_a_ticket_runs_in_its_own_worktree_and_is_journaled(self):
        from . import workspace
        self.enable()
        with self.settings(AI_WORKTREE_DIR=self.worktrees), self.captureOnCommitCallbacks(execute=True):
            self.as_(self.lead).post('/api/ai/runs/', {'task': self.task['id']}, format='json')
        run = AgentRun.objects.get(task_id=self.task['id'])
        self.assertEqual(run.status, 'completed', run.error)
        key = f"spl-{self.task['id']}"
        self.assertEqual(run.cwd, str(Path(self.worktrees) / Path(self.repo).name / key))
        self.assertEqual(workspace.current_branch(run.cwd), f'claude/{key}')
        self.assertEqual(workspace.current_branch(self.repo), 'main')  # the live checkout never moves
        kinds = [(e['kind'], e.get('ticket')) for e in self.journal()]
        self.assertEqual(kinds, [('start', f"SPL-{self.task['id']}"), ('finish', f"SPL-{self.task['id']}")])
        self.assertEqual(workspace.claims(self.repo), [])  # finished: the claim is released

    def test_parallel_sessions_see_each_other(self):
        from . import workspace
        self.enable()
        other = self.as_(self.lead).post('/api/pm/tasks/', {'title': 'Settle up via Khalti', 'column': self.cols['backlog']},
                                         format='json').data
        runs = []
        with self.settings(AI_WORKTREE_DIR=self.worktrees):
            for task in (self.task, other):
                run = AgentRun.objects.create(project_id=self.project['id'], task_id=task['id'], title=task['title'], status='running')
                run.cwd, _ = workspace.prepare(run, self.repo)
                run.save(update_fields=['cwd'])
                workspace.claim(self.repo, run, run.cwd)
                runs.append(run)
        self.assertNotEqual(runs[0].cwd, runs[1].cwd)
        claims = {'mode': 'agent', 'run': runs[1].pk}
        text, err = mcp.agent_call(claims, 'log_note', {'text': 'Changed the settlement API shape', 'kind': 'change'})
        self.assertFalse(err, text)
        text, err = mcp.agent_call({'mode': 'agent', 'run': runs[0].pk}, 'project_context', {})
        self.assertFalse(err, text)
        self.assertIn('Settle up via Khalti', text)          # the other session
        self.assertIn(f"claude/spl-{other['id']}", text)       # its branch
        self.assertIn('Changed the settlement API shape', text)  # its journal note
        self.assertTrue(mcp.agent_call(claims, 'log_note', {'text': 'x', 'kind': 'deploy'})[1])  # agents can't fake deploys

    def test_deny_rules_and_plugins_reach_the_cli(self):
        from .runner import agent_cmd
        from .models import ProjectAgent
        self.enable()
        cfg = ProjectAgent.objects.get(project_id=self.project['id'])
        cfg.allowed_tools = 'Bash(npm ci*)\n!Bash(npm run deploy*)'
        run = AgentRun.objects.create(project_id=self.project['id'], task_id=self.task['id'], title='t')
        with self.settings(AI_PLUGIN_DIRS=[self.worktrees, '/no/such/plugin']):
            cmd, _ = agent_cmd(run, cfg)
        allowed = cmd[cmd.index('--allowedTools') + 1].split(',')
        denied = cmd[cmd.index('--disallowedTools') + 1].split(',')
        self.assertIn('Bash(npm ci*)', allowed)
        self.assertIn('Bash(npm run deploy*)', denied)
        self.assertNotIn('!Bash(npm run deploy*)', allowed)
        self.assertEqual(cmd[cmd.index('--plugin-dir') + 1], self.worktrees)
        self.assertEqual(cmd.count('--plugin-dir'), 1)  # missing directories are skipped


PROJ = '/usr/local/bin/proj'


@__import__('unittest').skipUnless(Path(PROJ).exists(), 'the server-projects skill (proj) is not installed here')
class DeployTests(GitRepoTestBase):
    """Ship / deploy / restart from the workspace go through proj, for super admins only."""

    def setUp(self):
        super().setUp()
        import subprocess
        from unittest import mock
        manifests = tempfile.mkdtemp(prefix='manifests-')
        Path(manifests, 'testproj.json').write_text(json.dumps({
            'slug': 'testproj', 'name': 'Test', 'path': self.repo, 'main': 'main', 'services': [],
            'deploy': 'echo DEPLOY-RAN', 'backup': 'echo BACKUP-RAN', 'migrations': {'paths': ['db/']}}))
        patcher = mock.patch.dict('os.environ', {'PROJ_MANIFESTS': manifests, 'PROJ_WORKTREES': self.worktrees})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.branch = f"claude/spl-{self.task['id']}"
        subprocess.run(['git', '-C', self.repo, 'checkout', '-qb', self.branch], check=True)
        Path(self.repo, 'feature.txt').write_text('new\n')
        subprocess.run(['git', '-C', self.repo, 'add', '.'], check=True)
        subprocess.run(['git', '-C', self.repo, 'commit', '-qm', 'feature'], check=True)
        subprocess.run(['git', '-C', self.repo, 'checkout', '-q', 'main'], check=True)
        self.enable()

    def url(self, action):
        return f"/api/ai/projects/{self.project['id']}/{action}/"

    def test_only_super_admins_reach_production(self):
        for user in (self.lead, self.dev):
            self.assertEqual(self.as_(user).get(self.url('server')).status_code, 403)
            self.assertEqual(self.as_(user).post(self.url('ship'), {'branch': self.branch}, format='json').status_code, 403)
            self.assertEqual(self.as_(user).post(self.url('restart')).status_code, 403)
        self.assertIsNone(self.as_(self.lead).get(f"/api/ai/tasks/{self.task['id']}/").data['ship'])

    def test_ship_merges_deploys_and_closes_the_ticket(self):
        from .models import DeployRun
        data = self.as_(self.boss).get(self.url('server')).data
        self.assertTrue(data['registered'])
        ready = {b['branch']: b for b in data['branches']}
        self.assertEqual(ready[self.branch]['task_key'], f"SPL-{self.task['id']}")
        self.assertEqual(self.as_(self.boss).get(f"/api/ai/tasks/{self.task['id']}/").data['ship']['ahead'], 1)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.as_(self.boss).post(self.url('ship'), {'branch': self.branch}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        run = DeployRun.objects.get(pk=r.data['id'])
        self.assertEqual(run.status, 'succeeded', run.output)
        self.assertIn('DEPLOY-RAN', run.output)
        self.assertTrue(Path(self.repo, 'feature.txt').exists())  # merged into the live checkout
        task = Task.objects.get(pk=self.task['id'])
        self.assertEqual(task.column.status, 'done')
        self.assertTrue(Comment.objects.filter(task=task, author=self.boss, body__contains='Shipped to production').exists())
        kinds = [e['kind'] for e in self.journal()]
        self.assertIn('merge', kinds)
        self.assertIn('deploy', kinds)
        detail = self.as_(self.boss).get(f'/api/ai/deploys/{run.pk}/').data
        self.assertIn('DEPLOY-RAN', detail['output'])
        self.assertEqual(self.as_(self.lead).get(f'/api/ai/deploys/{run.pk}/').status_code, 403)
        self.assertEqual(self.as_(self.boss).get(self.url('server')).data['branches'], [])  # nothing left to ship

    def test_bad_branches_and_parallel_deploys_are_refused(self):
        from .models import DeployRun
        for branch in ('main', 'no/such', '--force', 'a..b'):
            r = self.as_(self.boss).post(self.url('ship'), {'branch': branch}, format='json')
            self.assertEqual(r.status_code, 400, branch)
        DeployRun.objects.create(project_id=self.project['id'], kind='deploy', status='running', started_by=self.boss)
        r = self.as_(self.boss).post(self.url('deploy'))
        self.assertEqual(r.status_code, 400)
        self.assertIn('already running', str(r.data))

    def test_unregistered_checkout_is_refused(self):
        with __import__('unittest').mock.patch.dict('os.environ', {'PROJ_MANIFESTS': tempfile.mkdtemp()}):
            r = self.as_(self.boss).post(self.url('deploy'))
            self.assertEqual(r.status_code, 400)
            self.assertFalse(self.as_(self.boss).get(self.url('server')).data['registered'])


class EnvironmentTests(AITestBase):
    def test_sessions_never_get_platform_secrets(self):
        from unittest import mock
        from . import runner
        env = {'PATH': '/usr/bin', 'HOME': '/root', 'SECRET_KEY': 's', 'DB_PASSWORD': 'p', 'DB_NAME': 'prod',
               'ZOHO_CLIENT_SECRET': 'z', 'CELERY_BROKER_URL': 'redis://x', 'ANTHROPIC_API_KEY': 'k', 'AI_EXTRA_PATH': '/x',
               'DJANGO_SETTINGS_MODULE': 'config.settings'}
        with mock.patch.dict('os.environ', env, clear=True):
            cli = runner.claude_env(secrets=False)
            platform = runner.claude_env()
        self.assertFalse({'SECRET_KEY', 'DB_PASSWORD', 'DB_NAME', 'ZOHO_CLIENT_SECRET', 'CELERY_BROKER_URL', 'ANTHROPIC_API_KEY',
                          'DJANGO_SETTINGS_MODULE'} & set(cli))
        self.assertEqual(platform['DJANGO_SETTINGS_MODULE'], 'config.settings')  # the MCP server is manage.py ai_mcp
        self.assertEqual(cli['HOME'], '/root')
        self.assertEqual(platform['DB_PASSWORD'], 'p')  # the MCP server is the platform and keeps them
        self.assertNotIn('ANTHROPIC_API_KEY', platform)

    def test_deploys_run_without_platform_settings(self):
        from unittest import mock
        from . import deploys
        env = {'PATH': '/usr/bin', 'HOME': '/root', 'SECRET_KEY': 's', 'DB_PASSWORD': 'p', 'ANTHROPIC_API_KEY': 'k',
               'DJANGO_SETTINGS_MODULE': 'config.settings'}
        with mock.patch.dict('os.environ', env, clear=True):
            out = deploys.env()
        self.assertFalse({'SECRET_KEY', 'DB_PASSWORD', 'ANTHROPIC_API_KEY', 'DJANGO_SETTINGS_MODULE'} & set(out))
        self.assertEqual(out['HOME'], '/root')
