"""Server health: the access list, service operations and their guard rails, domain checks and alerts, Claude's
resource limits and admission. Nothing here touches the real systemd, nginx or network: probes are patched."""
import tempfile
from pathlib import Path
from unittest import mock

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.ai import isolation
from apps.ai.models import AgentRun, AISettings, ChatConversation
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.users.models import User

from . import probe, services
from .models import HealthSample, ServerAccess, ServerAction

UNITS = ['nginx.service', 'splitup.service', 'thimitech-portfolio.service']


class Base(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username='own', email='own@srv.test', password='x', role='super_admin')
        cls.dev = User.objects.create_user(username='dev', email='dev@srv.test', password='x', role='employee')
        cls.hr = User.objects.create_user(username='hr', email='hr@srv.test', password='x', role='hr_admin')
        ServerAccess.objects.create(user=cls.owner)
        ServerAccess.objects.create(user=cls.dev, granted_by=cls.owner)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client


class AccessTests(Base):
    def test_only_people_on_the_list_get_in(self):
        with mock.patch.object(services, 'live', return_value={}), mock.patch.object(probe, 'available', return_value=True):
            self.assertEqual(self.as_(self.hr).get('/api/server/live/').status_code, 403)
            self.assertEqual(self.as_(self.dev).get('/api/server/live/').status_code, 200)
        # a super admin taken off the list is out too (they can add themselves back)
        ServerAccess.objects.filter(user=self.owner).delete()
        self.assertEqual(self.as_(self.owner).get('/api/server/domains/').status_code, 403)
        self.assertEqual(self.as_(self.owner).post('/api/server/access/', {'user': self.owner.pk}).status_code, 201)
        self.assertEqual(self.as_(self.owner).get('/api/server/history/').status_code, 200)

    def test_super_admins_manage_the_list(self):
        self.assertEqual(self.as_(self.dev).post('/api/server/access/', {'user': self.hr.pk}).status_code, 403)
        self.assertEqual(self.as_(self.dev).delete(f'/api/server/access/{self.owner.pk}/').status_code, 403)
        listing = self.as_(self.dev).get('/api/server/access/').data
        self.assertFalse(listing['can_manage'])
        self.assertNotIn('candidates', listing)

        self.as_(self.owner).post('/api/server/access/', {'user': self.hr.pk})
        self.assertTrue(services.has_access(self.hr))
        self.assertIn(self.hr.pk, [p['id'] for p in self.as_(self.owner).get('/api/server/access/').data['people']])
        self.as_(self.owner).delete(f'/api/server/access/{self.hr.pk}/')
        self.assertFalse(services.has_access(self.hr))

    def test_me_carries_the_flag(self):
        self.assertEqual(self.as_(self.dev).get('/api/me/').data['server'], {'access': True, 'manage': False})
        self.assertEqual(self.as_(self.hr).get('/api/me/').data['server'], {'access': False, 'manage': False})
        self.assertEqual(self.as_(self.owner).get('/api/me/').data['server'], {'access': True, 'manage': True})

    def test_nav_badge_counts_failures_for_the_list_only(self):
        HealthSample.objects.create(failed_units=['splitup.service'], domains={'a.test': [0, 10, None, 'refused'], 'b.test': [200, 9, 40, '']})
        self.assertEqual(self.as_(self.dev).get('/api/nav-counts/').data['server_alerts'], 2)
        self.assertEqual(self.as_(self.hr).get('/api/nav-counts/').data['server_alerts'], 0)


@mock.patch.object(services, 'discover', return_value=UNITS)
@mock.patch.object(services, 'own_unit', return_value='thimitech-portfolio.service')
@mock.patch.object(probe, 'has_systemd', return_value=True)
class OperateTests(Base):
    def test_restart_runs_systemctl_and_is_recorded(self, *_):
        with mock.patch.object(probe, 'systemctl', return_value=(True, '')) as ctl:
            r = self.as_(self.dev).post('/api/server/operate/', {'unit': 'splitup.service', 'operation': 'restart'})
        self.assertEqual(r.status_code, 200, r.data)
        ctl.assert_called_once_with('restart', '--no-block', '--', 'splitup.service')
        a = ServerAction.objects.get()
        self.assertEqual((a.unit, a.operation, a.succeeded, a.user), ('splitup.service', 'restart', True, self.dev))
        self.assertTrue(AuditLog.objects.filter(target_model='server.serveraction', target_id=str(a.pk)).exists())

    def test_only_listed_units_and_known_operations(self, *_):
        with mock.patch.object(probe, 'systemctl', return_value=(True, '')) as ctl:
            bad = [self.as_(self.dev).post('/api/server/operate/', d) for d in (
                {'unit': 'ssh.service', 'operation': 'stop'},
                {'unit': 'splitup.service; reboot', 'operation': 'restart'},
                {'unit': 'splitup.service', 'operation': 'mask'},
            )]
        self.assertEqual([r.status_code for r in bad], [400, 400, 400])
        ctl.assert_not_called()

    def test_what_the_workspace_needs_can_restart_but_not_stop(self, *_):
        with mock.patch.object(probe, 'systemctl', return_value=(True, '')) as ctl:
            for unit in ('thimitech-portfolio.service', 'nginx.service'):
                self.assertEqual(self.as_(self.dev).post('/api/server/operate/', {'unit': unit, 'operation': 'stop'}).status_code, 400)
                self.assertEqual(self.as_(self.dev).post('/api/server/operate/', {'unit': unit, 'operation': 'restart'}).status_code, 200)
            self.assertEqual(self.as_(self.dev).post('/api/server/operate/', {'unit': 'splitup.service', 'operation': 'stop'}).status_code, 200)
        self.assertEqual(ctl.call_count, 3)

    def test_a_refusal_is_reported(self, *_):
        with mock.patch.object(probe, 'systemctl', return_value=(False, 'Job failed')):
            r = self.as_(self.dev).post('/api/server/operate/', {'unit': 'splitup.service', 'operation': 'start'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data['succeeded'], r.data['output']), (False, 'Job failed'))
        self.assertFalse(ServerAction.objects.get().succeeded)


class DomainTests(Base):
    def test_server_names_come_from_enabled_sites(self):
        d = tempfile.mkdtemp()
        Path(d, 'app').write_text("""
server { listen 80; server_name app.example.com www.app.example.com; return 301 https://$host$request_uri; }
server { listen 443 ssl; server_name app.example.com; }
server { listen 80 default_server; server_name _ localhost 10.0.0.1; }
server { listen 80; server_name plain.example.org; }
""")
        with override_settings(SERVER_NGINX_SITES=d):
            self.assertEqual(services.nginx_domains(),
                             {'app.example.com': True, 'www.app.example.com': False, 'plain.example.org': False})

    def test_uptime_and_current_state(self):
        for status in (200, 0, 200, 200):
            HealthSample.objects.create(domains={'a.test': [status, 50, 30, '' if status else 'timed out']})
        with mock.patch.object(services, 'nginx_domains', return_value={'a.test': True}):
            row = self.as_(self.dev).get('/api/server/domains/').data['domains'][0]
        self.assertEqual((row['host'], row['up'], row['uptime_24h'], row['cert_days']), ('a.test', True, 75.0, 30))
        self.assertEqual(row['history'], [1, 0, 1, 1])
        self.assertIsNotNone(row['last_down'])


@mock.patch.object(services, 'units_state', return_value=[])
@mock.patch.object(probe, 'has_systemd', return_value=False)
class SampleTests(Base):
    def test_a_domain_alerts_after_two_failed_checks_and_on_recovery(self, *_):
        results = iter([{'a.test': [200, 9, 60, '']}, {'a.test': [0, 9, None, 'refused']},
                        {'a.test': [0, 9, None, 'refused']}, {'a.test': [0, 9, None, 'refused']}, {'a.test': [200, 9, 60, '']}])
        with mock.patch.object(services, 'check_domains', side_effect=lambda: next(results)):
            titles = []
            for _ in range(5):
                services.sample()
                titles.append(sorted(Notification.objects.filter(recipient=self.dev).values_list('title', flat=True)))
        self.assertEqual(titles[1], [])  # one failure: nothing yet
        self.assertEqual(titles[2], ['a.test is down'])
        self.assertEqual(titles[3], ['a.test is down'])  # still down: no repeat
        self.assertEqual(titles[4], ['a.test is back up', 'a.test is down'])
        self.assertFalse(Notification.objects.filter(recipient=self.hr).exists())

    def test_old_samples_are_pruned(self, *_):
        old = HealthSample.objects.create()
        HealthSample.objects.filter(pk=old.pk).update(at=timezone.now() - timezone.timedelta(days=30))
        with mock.patch.object(services, 'check_domains', return_value={}):
            services.sample()
        self.assertFalse(HealthSample.objects.filter(pk=old.pk).exists())
        self.assertEqual(HealthSample.objects.count(), 1)

    def test_history_is_thinned(self, *_):
        HealthSample.objects.bulk_create([HealthSample(cpu_pct=i, services={'x.service': [i, 1.0]}) for i in range(900)])
        data = self.as_(self.dev).get('/api/server/history/?hours=24&unit=x.service').data
        self.assertLessEqual(len(data['points']), 300)
        self.assertEqual(data['points'][0]['unit'], [0, 1.0])


class LimitTests(Base):
    def test_limits_are_validated_and_saved(self):
        with mock.patch('apps.ai.isolation.apply_limits') as apply:
            r = self.as_(self.dev).patch('/api/server/ai-limits/', {'memory_max_mb': 4096, 'run_memory_max_mb': 1024,
                                                                   'cpu_weight': 30}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        apply.assert_called_once()
        s = AISettings.load()
        self.assertEqual((s.memory_max_mb, s.run_memory_max_mb, s.cpu_weight), (4096, 1024, 30))
        bad = self.as_(self.dev).patch('/api/server/ai-limits/', {'run_memory_max_mb': 8000, 'cpu_weight': 0}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(set(bad.data), {'run_memory_max_mb', 'cpu_weight'})
        self.assertEqual(self.as_(self.hr).get('/api/server/ai-limits/').status_code, 403)


@override_settings(AI_RUN_INLINE=True)
class AdmissionTests(Base):
    def setUp(self):
        from django.core.cache import cache
        cache.delete(isolation.DEFERRED_KEY)

    def test_chat_waits_when_too_many_answer_or_memory_is_short(self):
        AISettings.objects.update_or_create(pk=1, defaults={'max_parallel_chats': 1})
        conv = ChatConversation.objects.create(user=self.owner)
        ChatConversation.objects.create(user=self.dev, status='running')
        r = self.as_(self.owner).post(f'/api/ai/chats/{conv.pk}/send/', {'text': 'hi'})
        self.assertEqual(r.status_code, 503)
        ChatConversation.objects.filter(user=self.dev).update(status='idle')
        with mock.patch('apps.ai.isolation.memory_ok', return_value=False):
            r = self.as_(self.owner).post(f'/api/ai/chats/{conv.pk}/send/', {'text': 'hi'})
        self.assertEqual(r.status_code, 503)
        self.assertIn('memory', r.data['detail'])
        self.assertIsNotNone(isolation.deferred_at())
        self.assertFalse(conv.messages.exists())

    def test_queued_sessions_wait_for_memory(self):
        from apps.ai import runner
        from apps.pm.models import Project
        project = Project.objects.create(name='P', key='PP', lead=self.owner)
        run = AgentRun.objects.create(project=project, title='t', status=AgentRun.Status.QUEUED)
        with mock.patch('apps.ai.isolation.memory_ok', return_value=False), mock.patch.object(runner, 'launch') as launch:
            runner.start_queued()
        launch.assert_not_called()
        self.assertIsNotNone(isolation.deferred_at())
        with mock.patch('apps.ai.isolation.memory_ok', return_value=True), mock.patch.object(runner, 'launch') as launch:
            runner.start_queued()
        launch.assert_called_once_with('agent', run.pk)


class IsolationTests(Base):
    @override_settings(AI_ISOLATION='on', AI_RUN_INLINE=False, AI_SLICE='thimiai.slice')
    def test_sessions_run_in_a_capped_scope_and_deploys_in_an_uncapped_one(self):
        AISettings.objects.update_or_create(pk=1, defaults={'run_memory_max_mb': 1000})
        with mock.patch.object(probe, 'systemctl', return_value=(True, '')) as ctl:
            cmd = isolation.scoped(['python', 'manage.py', 'ai_run', 'agent', '7'], 'agent', 7)
            ops = isolation.scoped(['python', 'manage.py', 'ai_deploy', '3'], 'deploy', 3, limited=False)
        self.assertEqual(cmd[:2], ['systemd-run', '--scope'])
        self.assertIn('MemoryMax=1000M', cmd)
        self.assertIn('--slice=thimiai.slice', cmd)
        self.assertEqual(cmd[cmd.index('--') + 1:], ['python', 'manage.py', 'ai_run', 'agent', '7'])
        self.assertEqual(ctl.call_args.args[:3], ('set-property', '--runtime', 'thimiai.slice'))
        self.assertNotIn('MemoryMax=1000M', ops)
        self.assertIn('--slice=thimiops.slice', ops)

    @override_settings(AI_ISOLATION='off')
    def test_off_leaves_commands_alone(self):
        self.assertEqual(isolation.scoped(['x'], 'chat', 1), ['x'])


class ProbeTests(Base):
    def test_proc_files_are_parsed(self):
        root = Path(tempfile.mkdtemp())
        (root / 'pressure').mkdir()
        (root / 'meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 250 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')
        (root / 'pressure' / 'memory').write_text('some avg10=1.50 avg60=2.25 avg300=0.10 total=5\n'
                                                  'full avg10=0.00 avg60=0.50 avg300=0.00 total=1\n')
        (root / '42').mkdir()
        (root / '42' / 'cmdline').write_text('manage.py\x00ai_mcp\x00' + 'a' * 60)
        with mock.patch.object(probe, 'PROC', root):
            self.assertEqual(probe.meminfo()['used'], 750 * 1024)
            self.assertEqual(probe.pressure('memory')['some']['avg60'], 2.25)
            self.assertEqual(probe.cmdline(42), 'manage.py ai_mcp …')
