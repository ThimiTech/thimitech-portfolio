"""Traffic (nginx logs -> hourly per-domain buckets) and the journal error scan. Everything runs on temporary
config and log files; nothing reads the real nginx or journal."""
import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.users.models import User

from . import errors, probe, services, traffic
from .models import LogCursor, ServerAccess, TrafficBucket


def stamp(at):
    return at.strftime('%d/%b/%Y:%H:%M:%S +0000')


def line(path='/', status=200, size=100, ip='203.0.113.5', agent='Mozilla/5.0 (Windows NT 10.0) Chrome/126.0 Safari/537.36',
         referer='-', at=None, method='GET', extra=''):
    at = at or timezone.now() - timedelta(minutes=2)
    return f'{ip} - - [{stamp(at)}] "{method} {path} HTTP/1.1" {status} {size} "{referer}" "{agent}"{extra}\n'


class NginxFixture:
    """A throwaway nginx layout: nginx.conf (http-level logs), two sites, one with its own log."""

    def make_nginx(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'sites').mkdir()
        (root / 'logs').mkdir()
        self.logs = root / 'logs'
        self.shared = self.logs / 'access.log'
        self.own = self.logs / 'shop.access.log'
        self.err = self.logs / 'error.log'
        for f in (self.shared, self.own, self.err):
            f.write_text('')
        (root / 'nginx.conf').write_text(f"""
            user root;
            http {{
                # access_log /nowhere.log;
                access_log {self.shared};
                error_log {self.err};
                include /etc/nginx/sites-enabled/*;
            }}""")
        (root / 'sites' / 'main').write_text("""
            server { listen 443 ssl; server_name example.test www.example.test;
                     location / { proxy_pass http://127.0.0.1:8000; } }
            server { listen 443 ssl; server_name blog.example.test; access_log off; }
            server { listen 80 default_server; server_name _; return 444; }""")
        (root / 'sites' / 'shop').write_text(f"""
            server {{ listen 443 ssl; server_name shop.example.test;
                      access_log {self.own}; location /api/ {{ proxy_pass http://127.0.0.1:9000; }} }}""")
        self.settings = override_settings(SERVER_NGINX_CONF=str(root / 'nginx.conf'), SERVER_NGINX_SITES=str(root / 'sites'))
        self.settings.enable()
        self.addCleanup(self.settings.disable)
        self.addCleanup(self.tmp.cleanup)
        cache.clear()

    def append(self, path, *lines):
        with open(path, 'a') as f:
            f.writelines(lines)


class ParsingTests(TestCase):
    def test_paths_lose_queries_ids_and_tokens(self):
        self.assertEqual(traffic.norm_path('/api/pm/tasks/123/?token=abc'), '/api/pm/tasks/{id}/')
        self.assertEqual(traffic.norm_path('/s/Ab3dEf9hIj2kLm4nOp6qRs8t/'), '/s/{token}/')
        self.assertEqual(traffic.norm_path('/x/0b5f0f1e-8a43-4c1e-9f0a-1c2d3e4f5a6b'), '/x/{uuid}')
        self.assertEqual(traffic.norm_path('/assets/index-B9x8c7d6.js'), '/assets/*.js')
        self.assertTrue(traffic.is_api('/api/pm/'))
        self.assertFalse(traffic.is_api('/apply'))

    def test_access_lines_combined_and_extended(self):
        r = traffic.parse_access(line('/api/x/?q=1', 502, extra=' host=Shop.Example.test rt=1.250 urt=1.249 cip=-').rstrip())
        self.assertEqual((r['status'], r['host'], r['ms'], r['method']), (502, 'Shop.Example.test', 1250.0, 'GET'))
        self.assertIsNone(traffic.parse_access('garbage'))
        tls = traffic.parse_access(f'1.2.3.4 - - [{stamp(timezone.now())}] "\\x16\\x03\\x01" 400 150 "-" "-"')
        self.assertEqual((tls['path'], tls['status']), ('', 400))
        # behind Cloudflare: the edge address is flagged, and cip= gives the visitor
        edge = traffic.parse_access(line(ip='172.70.1.1').rstrip())
        self.assertEqual(edge['via'], 'cloudflare-edge')
        real = traffic.parse_access(line(ip='172.70.1.1', extra=' host=a.test cip=198.51.100.7').rstrip())
        self.assertEqual((real['ip'], real['via']), ('198.51.100.7', 'cloudflare'))

    def test_agents_and_error_lines(self):
        self.assertEqual(traffic.agent_name('Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)'), 'Googlebot')
        self.assertEqual(traffic.agent_name('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1'), 'Safari · iOS')
        e = traffic.parse_error('2026/12/20 07:16:39 [error] 12#12: *345 connect() failed (111: Connection refused) while connecting '
                                'to upstream, client: 1.2.3.4, server: shop.example.test, request: "GET / HTTP/1.1", '
                                'upstream: "http://127.0.0.1:9000/", host: "shop.example.test"')
        self.assertEqual((e['level'], e['host']), ('error', 'shop.example.test'))
        self.assertEqual(e['message'], 'connect() failed (N: Connection refused) while connecting to upstream')


class SourceTests(NginxFixture, TestCase):
    def setUp(self):
        self.make_nginx()

    def test_each_site_maps_to_the_log_it_writes(self):
        src = traffic.log_sources()
        self.assertEqual(src[str(self.shared)], {'kind': 'access', 'hosts': {'example.test'}})  # blog: access_log off; "_" has no name
        self.assertEqual(src[str(self.own)]['hosts'], {'shop.example.test'})
        self.assertEqual(src[str(self.err)]['kind'], 'error')
        self.assertEqual(src[str(self.err)]['hosts'], {'example.test', 'blog.example.test', 'shop.example.test'})


class IngestTests(NginxFixture, TestCase):
    def setUp(self):
        self.make_nginx()

    def bucket(self, host):
        return TrafficBucket.objects.get(host=host)

    def test_counts_are_attributed_and_never_doubled(self):
        self.append(self.own,
                    line('/api/cart/12/', 200, 500, extra=' rt=0.120'),
                    line('/api/cart/13/', 500, 20, extra=' rt=2.500'),
                    line('/api/cart/14/', 500, 20, extra=' rt=1.600'),
                    line('/api/cart/15/', 200, 20, extra=' rt=1.400'),
                    line('/', 200, 2000, ip='198.51.100.9', referer='https://news.example.org/post'),
                    line('/missing', 404),
                    line('/.env', 200, ip='192.0.2.66', agent='zgrab/0.x'),
                    line('/wp-login.php', 404, ip='192.0.2.66', agent='zgrab/0.x'))
        # the shared log has one writing site, so its plain lines are that site's; host= wins when present
        self.append(self.shared, line('/about'), line('/x', extra=' host=shop.example.test'), line('/y', extra=' host=203.0.113.250'),
                    line('/z', extra=' host=evil.invalid'))
        self.assertEqual(traffic.ingest(), 12)
        shop = self.bucket('shop.example.test')
        self.assertEqual((shop.requests, shop.api, shop.s5xx, shop.s4xx, shop.probes, shop.bots), (9, 4, 2, 2, 2, 2))
        self.assertEqual((shop.timed, shop.slow), (4, 3))
        self.assertEqual(shop.visitors, 3)
        self.assertEqual(shop.top['exposed'], {'/.env': 1})
        self.assertEqual(shop.top['refs'], {'news.example.org': 1})
        self.assertIn('500 GET /api/cart/{id}/', shop.top['errors'])
        self.assertNotIn('404 GET /wp-login.php', shop.top['errors'])  # probes are listed apart
        self.assertEqual(shop.top['slow']['GET /api/cart/{id}/'][0], 4)
        self.assertEqual(sum(v[0] for v in shop.minutes.values()), 9)
        self.assertEqual(self.bucket('example.test').requests, 1)
        self.assertEqual(self.bucket('203.0.113.250').requests, 1)
        self.assertEqual(self.bucket('(other)').requests, 1)
        self.assertTrue(LogCursor.objects.get(path=str(self.shared)).has_host)

        self.assertEqual(traffic.ingest(), 0)  # nothing new: nothing counted again
        self.append(self.own, line('/'), 'half a line without newline')
        self.assertEqual(traffic.ingest(), 1)
        self.assertEqual(self.bucket('shop.example.test').requests, 10)

    def test_rotation_finishes_the_old_file_first(self):
        self.append(self.own, line('/a'))
        traffic.ingest()
        self.append(self.own, line('/b'), line('/c'))
        os.rename(self.own, f'{self.own}.1')
        self.own.write_text(line('/d'))
        self.assertEqual(traffic.ingest(), 3)
        self.assertEqual(self.bucket('shop.example.test').requests, 4)

    def test_old_lines_are_skipped_and_old_buckets_pruned(self):
        self.append(self.own, line('/', at=timezone.now() - timedelta(days=60)))
        TrafficBucket.objects.create(host='old.test', hour=timezone.now() - timedelta(days=90))
        self.assertEqual(traffic.ingest(), 0)
        self.assertFalse(TrafficBucket.objects.filter(host='old.test').exists())

    def test_nginx_errors_count_per_site(self):
        now = datetime.now().strftime('%Y/%m/%d %H:%M:%S')
        self.append(self.err,
                    f'{now} [error] 1#1: *2 upstream timed out (110: Connection timed out), client: 1.2.3.4, server: shop.example.test, host: "shop.example.test"\n',
                    f'{now} [warn] 1#1: could not build optimal proxy_headers_hash\n')
        traffic.ingest()
        self.assertEqual(self.bucket('shop.example.test').nginx_errors, 1)
        groups = traffic.nginx_error_groups(24)
        self.assertEqual(groups['total'], 1)
        self.assertEqual(groups['groups'][0]['host'], 'shop.example.test')

    def test_a_burst_of_5xx_notifies_once(self):
        owner = User.objects.create_user(username='o', email='o@srv.test', password='x', role='super_admin')
        ServerAccess.objects.create(user=owner)
        self.append(self.own, *[line('/api/pay/', 502) for _ in range(25)], *[line('/') for _ in range(5)])
        traffic.ingest(alert=True)
        self.append(self.own, *[line('/api/pay/', 502) for _ in range(25)])
        traffic.ingest(alert=True)
        notes = Notification.objects.filter(recipient=owner, kind='server_alert')
        self.assertEqual(notes.count(), 1)
        self.assertIn('shop.example.test', notes.first().title)


@override_settings(SECURE_SSL_REDIRECT=False)  # independent of the .env the checks load (production sets it)
class TrafficApiTests(NginxFixture, APITestCase):
    def setUp(self):
        self.make_nginx()
        self.dev = User.objects.create_user(username='d', email='d@srv.test', password='x', role='employee')
        self.hr = User.objects.create_user(username='h', email='h@srv.test', password='x', role='hr_admin')
        ServerAccess.objects.create(user=self.dev)

    def test_report_covers_every_site_and_filters_by_one(self):
        self.append(self.own, line('/api/a/', 200), line('/api/a/', 503), line('/', 200, ip='198.51.100.1'))
        self.client.force_authenticate(self.dev)
        r = self.client.get('/api/server/traffic/?hours=6')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['totals']['requests'], 3)
        self.assertEqual(r.data['totals']['api'], 2)
        self.assertEqual(r.data['totals']['visitors'], 2)
        self.assertAlmostEqual(r.data['totals']['error_rate'], 33.33, places=1)
        hosts = {d['host']: d for d in r.data['domains']}
        self.assertEqual(hosts['shop.example.test']['requests'], 3)
        self.assertEqual(hosts['blog.example.test']['requests'], 0)  # configured sites show up with no traffic too
        self.assertEqual(sum(p['requests'] for p in r.data['series']), 3)
        self.assertEqual(r.data['step'], 5)
        self.assertEqual(r.data['top']['api'][0], {'key': 'GET /api/a/', 'count': 2})
        cache.clear()
        one = self.client.get('/api/server/traffic/?hours=24&host=example.test').data
        self.assertEqual(one['totals']['requests'], 0)
        self.assertEqual(self.client.get('/api/server/traffic/?hours=week').status_code, 400)
        long = self.client.get('/api/server/traffic/?hours=720').data
        self.assertEqual((long['step'], long['totals']['requests'], long['totals']['visitors']), (60, 3, None))

    def test_only_the_access_list(self):
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get('/api/server/traffic/').status_code, 403)
        self.assertEqual(self.client.get('/api/server/errors/').status_code, 403)


def journal(unit, msg, prio=6, at=None):
    at = at or timezone.now()
    return json.dumps({'_SYSTEMD_UNIT': unit, 'MESSAGE': msg, 'PRIORITY': str(prio), '__REALTIME_TIMESTAMP': str(int(at.timestamp() * 1e6))})


@override_settings(SECURE_SSL_REDIRECT=False)
class ErrorScanTests(APITestCase):
    LINES = [
        journal('api.service', '10.0.0.1 - "GET /x HTTP/1.1" 200'),
        journal('api.service', 'Internal Server Error: /api/orders/12/'),
        journal('api.service', 'Traceback (most recent call last):'),
        journal('api.service', '  File "/srv/app/views.py", line 40, in get'),
        journal('api.service', 'KeyError: \'customer\''),
        journal('api.service', 'Internal Server Error: /api/orders/13/'),
        journal('api.service', 'KeyError: \'customer\''),
        journal('web.service', 'listening on :3000'),
        journal('web.service', 'disk quota low', prio=3),
        journal('web.service', 'password=hunter2 rejected', prio=2),
        journal('other.service', 'FATAL boom'),
        'not json',
    ]

    def test_groups_count_and_keep_the_traceback(self):
        groups, per_unit, _hourly = errors.scan(self.LINES, {'api.service', 'web.service'})
        by = {(g['unit'], g['key']): g for g in groups.values()}
        self.assertEqual(by[('api.service', 'Internal Server Error: /api/orders/N/')]['count'], 2)
        key_error = by[('api.service', 'KeyError: "…"')]
        self.assertEqual(key_error['count'], 2)
        self.assertIn('Traceback (most recent call last):', key_error['context'])
        self.assertEqual(per_unit, {'api.service': 4, 'web.service': 2})
        self.assertNotIn('hunter2', json.dumps([[g['sample'], g['key'], g['context']] for g in groups.values()]))
        self.assertFalse(any(g['unit'] == 'other.service' for g in groups.values()))

    def test_endpoint(self):
        dev = User.objects.create_user(username='e', email='e@srv.test', password='x', role='employee')
        ServerAccess.objects.create(user=dev)
        cache.clear()
        self.client.force_authenticate(dev)
        with mock.patch.object(services, 'discover', return_value=['api.service', 'web.service']), \
                mock.patch.object(probe, 'has_systemd', return_value=True), \
                mock.patch.object(services, 'units_state', return_value=[{'unit': 'api.service', 'project': 'shop'}]), \
                mock.patch.object(errors, 'read_journal', return_value=self.LINES) as read:
            r = self.client.get('/api/server/errors/?hours=6&unit=api.service')
        self.assertEqual(r.status_code, 200, r.data)
        read.assert_called_once_with(['api.service'], 6)
        self.assertEqual(r.data['total'], 4)
        self.assertEqual(r.data['groups'][0]['project'], 'shop')
        self.assertIn('nginx', r.data)
