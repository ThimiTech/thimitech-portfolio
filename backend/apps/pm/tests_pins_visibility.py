"""Dashboard pins, the per-document Visibility view with summaries for people below the level, and assignment email."""
import shutil
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.mail.models import MailAccount
from apps.notifications.models import Notification
from apps.users.models import Clearance, User

from .models import Document, Note

MEDIA = tempfile.mkdtemp()


def make(name, role, clearance=Clearance.INTERNAL):
    return User.objects.create_user(username=name, email=f'{name}@pv.test', password='x', role=role, clearance=clearance,
                                    first_name=name.title())


@override_settings(MEDIA_ROOT=MEDIA, CELERY_TASK_ALWAYS_EAGER=True,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', FRONTEND_URL='https://app.test')
class PinVisibilityTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.lead = make('lead', 'manager', Clearance.RESTRICTED)
        cls.dev = make('dev', 'employee')
        cls.outsider = make('outsider', 'employee')

    def setUp(self):
        self.client.force_authenticate(self.lead)
        self.project = self.client.post('/api/pm/projects/', {'name': 'Atlas', 'key': 'ATL', 'members': [self.dev.pk]}, format='json').data
        self.col = self.project['boards'][0]['columns'][0]['id']

    def as_(self, u):
        self.client.force_authenticate(u)
        return self.client

    def test_pin_shows_on_my_dashboard_only(self):
        pid = self.project['id']
        self.assertFalse(self.project['pinned'])
        self.assertEqual(self.as_(self.dev).post(f'/api/pm/projects/{pid}/pin/').status_code, 204)
        self.client.post(f'/api/pm/projects/{pid}/pin/')  # idempotent
        self.assertTrue(self.client.get(f'/api/pm/projects/{pid}/').data['pinned'])
        pins = self.client.get('/api/dashboard/').data['pinned_projects']
        self.assertEqual([(p['id'], p['key']) for p in pins], [(pid, 'ATL')])
        self.assertEqual(self.as_(self.lead).get('/api/dashboard/').data['pinned_projects'], [])
        self.assertEqual(self.as_(self.outsider).post(f'/api/pm/projects/{pid}/pin/').status_code, 404)
        self.as_(self.dev).delete(f'/api/pm/projects/{pid}/pin/')
        self.assertEqual(self.client.get('/api/dashboard/').data['pinned_projects'], [])

    def test_summary_shows_below_level_without_the_content(self):
        pid = self.project['id']
        doc = self.client.post('/api/pm/documents/', {'project': pid, 'title': 'Contract', 'classification': Clearance.RESTRICTED,
                                                      'summary': 'Signed contract with the client; ask the lead.',
                                                      'file': SimpleUploadedFile('c.pdf', b'%PDF-1.4 x')}, format='multipart').data
        self.client.post('/api/pm/notes/', {'project': pid, 'title': 'Pricing', 'body': 'secret numbers',
                                            'classification': Clearance.CONFIDENTIAL}, format='json')  # no summary
        dev = self.as_(self.dev)
        self.assertEqual(dev.get(f"/api/pm/documents/{doc['id']}/").status_code, 404)
        self.assertEqual(dev.get(f"/api/pm/documents/{doc['id']}/file/").status_code, 404)
        locked = dev.get('/api/pm/locked/', {'project': pid}).data
        self.assertEqual([(r['kind'], r['title'], r['summary']) for r in locked],
                         [('document', 'Contract', 'Signed contract with the client; ask the lead.')])
        self.assertNotIn('url', locked[0])
        self.assertEqual(self.as_(self.lead).get('/api/pm/locked/', {'project': pid}).data, [])
        self.assertEqual(self.as_(self.outsider).get('/api/pm/locked/', {'project': pid}).status_code, 404)

    def test_visibility_lists_who_can_open(self):
        note = self.client.post('/api/pm/notes/', {'project': self.project['id'], 'title': 'Estimate', 'body': '…',
                                                   'classification': Clearance.CONFIDENTIAL}, format='json').data
        v = self.client.get(f"/api/pm/notes/{note['id']}/visibility/").data
        self.assertEqual([p['name'] for p in v['can_open']], ['Lead'])
        self.assertEqual((v['below'], v['classification'], v['max_level']), (1, Clearance.CONFIDENTIAL, Clearance.RESTRICTED))
        self.assertEqual({lv['level']: lv['can_open'] for lv in v['levels']}, {4: 0, 3: 1, 2: 1, 1: 2})
        self.assertNotIn('outsider', str(v))
        self.client.patch(f"/api/pm/notes/{note['id']}/", {'classification': Clearance.INTERNAL}, format='json')
        self.assertEqual(self.as_(self.dev).get(f"/api/pm/notes/{note['id']}/visibility/").data['below'], 0)
        self.assertEqual(Note.objects.get(pk=note['id']).classification, Clearance.INTERNAL)
        self.assertFalse(Document.objects.exists())

    def test_assigning_a_task_notifies_and_emails_the_connected_mailbox(self):
        MailAccount.objects.create(user=self.dev, account_id='1', email='dev.mailbox@pv.test', accounts_server='https://accounts.zoho.com',
                                   mail_server='https://mail.zoho.com', refresh_token_enc='x')
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post('/api/pm/tasks/', {'title': 'Ship the map', 'column': self.col, 'assignee': self.dev.pk,
                                                   'priority': 'high', 'due_date': '2026-12-15'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(Notification.objects.filter(recipient=self.dev, kind='task_assigned').exists())
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ['dev.mailbox@pv.test'])
        self.assertIn(f"ATL-{r.data['id']}", m.subject)
        self.assertIn('Priority: High', m.body)
        self.assertIn(f"https://app.test/app/projects/{self.project['id']}/work?issue=ATL-{r.data['id']}", m.body)
        # assigning yourself sends nothing
        with self.captureOnCommitCallbacks(execute=True):
            self.client.patch(f"/api/pm/tasks/{r.data['id']}/", {'assignee': self.lead.pk}, format='json')
        self.assertEqual(len(mail.outbox), 1)

    def test_import_sends_one_digest_per_person(self):
        rows = '\n'.join(f'Mod\tEpic\tStory {i}\t\t\t\t\tdev@pv.test' for i in range(3))
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post('/api/pm/tasks/import/', {'project': self.project['id'], 'text': rows}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([m.to for m in mail.outbox], [['dev@pv.test']])
        self.assertIn('3 issues in ATL', mail.outbox[0].subject)
        self.assertEqual(Notification.objects.filter(recipient=self.dev, kind='task_assigned').count(), 1)
