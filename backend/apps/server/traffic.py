"""Traffic for every site nginx hosts: hits, API calls, visitors, status codes, errors, bandwidth, response times,
bots and attack probes, read from nginx's own logs into hourly per-domain buckets (`TrafficBucket`).

Where the lines come from: the `access_log` / `error_log` of each enabled server block, or nginx's http-level ones
when a block has none (`log_sources`). A line is attributed to a domain by, in order: a `host=` field on the line
(the `thimi` log format below), else the only site that writes to that file, else '' ("shared log, domain not
recorded"). Response times need `rt=` on the line. The format is the default `combined` with key=value fields
appended, so old and new lines parse alike:

    log_format thimi '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                     '"$http_referer" "$http_user_agent" host=$host rt=$request_time urt=$upstream_response_time '
                     'cip=$http_cf_connecting_ip';
    access_log /var/log/nginx/access.log thimi;      # in nginx.conf's http block, replacing the plain line

`cip=` matters behind Cloudflare: nginx otherwise logs Cloudflare's edge address, so "visitors" would count edges.
Lines from a Cloudflare address without `cip=` are counted under `top['via']['cloudflare-edge']` and the page says so.

Reading is incremental: `LogCursor` keeps each file's inode and byte offset, a rotated file (`access.log.1`) is
finished from where it was left, and each file is read under a row lock, so the beat task and a page asking for
fresh numbers never count a line twice. Query strings are never stored, ids and tokens in paths are collapsed to
`{id}` / `{token}`."""
import ipaddress
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.utils import timezone

from . import probe
from .models import HealthSample, LogCursor, TrafficBucket

MAX_READ = 32 * 1024 * 1024  # per file per run; a big backlog is caught up over the next runs
CAPS = {'ips': 500, 'slow': 80}
CAP = 60
SLOW_MS = 1000

# ---------------------------------------------------------------- nginx config


def _tokens(text):
    """nginx config -> tokens: words, quoted strings, ';', '{', '}'. Comments dropped."""
    return re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{};]|[^\s{};"\']+', re.sub(r'(?m)(^|\s)#[^\n]*', r'\1', text))


def parse_conf(text):
    """A list of (name, args, children) with nested blocks as children (None for simple directives)."""
    stack = [[]]
    words = []
    for tok in _tokens(text):
        if tok == ';':
            if words:
                stack[-1].append((words[0], words[1:], None))
            words = []
        elif tok == '{':
            block = []
            stack[-1].append((words[0] if words else '', words[1:], block))
            stack.append(block)
            words = []
        elif tok == '}':
            words = []
            if len(stack) > 1:
                stack.pop()
        else:
            words.append(tok.strip('"\''))
    return stack[0]


def _log_paths(directives, name):
    """Absolute file paths of the access_log / error_log directives at this level ('off' -> [])."""
    paths, seen = [], False
    for d, args, children in directives:
        if d == name and children is None and args:
            seen = True
            if args[0] != 'off' and args[0].startswith('/'):
                paths.append(args[0])
    return paths, seen


def _primary(directives):
    from .services import HOSTNAME
    for d, args, children in directives:
        if d == 'server_name' and children is None:
            for host in args:
                if HOSTNAME.match(host.lower()):
                    return host.lower()
    return ''


def log_sources():
    """{path: {'kind': 'access'|'error', 'hosts': set of each writing site's primary domain}}."""
    conf = Path(settings.SERVER_NGINX_CONF)
    http_level = []
    for d, _a, children in parse_conf(probe.read(conf)) if conf.is_file() else []:
        if d == 'http' and children:
            http_level += [c for c in children if c[2] is None]
    for extra in sorted((conf.parent / 'conf.d').glob('*.conf')) if conf.parent.is_dir() else []:
        http_level += [c for c in parse_conf(probe.read(extra)) if c[2] is None]
    servers = []
    site_dir = Path(settings.SERVER_NGINX_SITES)
    for f in sorted(site_dir.iterdir()) if site_dir.is_dir() else ():
        for d, _a, children in parse_conf(probe.read(f)):
            if d == 'server' and children is not None:
                servers.append(children)
            elif children is None:
                http_level.append((d, _a, children))
    defaults = {kind: _log_paths(http_level, f'{kind}_log')[0] for kind in ('access', 'error')}
    if not conf.is_file():  # no readable config: the distribution defaults, if they exist
        defaults = {'access': ['/var/log/nginx/access.log'], 'error': ['/var/log/nginx/error.log']}
    found = {}
    for kind, paths in defaults.items():
        for p in paths:
            found.setdefault(p, {'kind': kind, 'hosts': set()})
    for block in servers:
        host = _primary(block)
        for kind in ('access', 'error'):
            paths, seen = _log_paths(block, f'{kind}_log')
            for p in (paths if seen else defaults[kind]):
                found.setdefault(p, {'kind': kind, 'hosts': set()})
                if host:
                    found[p]['hosts'].add(host)
    return {p: v for p, v in found.items() if Path(p).is_file()}


# ---------------------------------------------------------------- one line

ACCESS = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "((?:[^"\\]|\\.)*)" (\d{3}) (\d+|-) "((?:[^"\\]|\\.)*)" "((?:[^"\\]|\\.)*)"(.*)$')
ERROR = re.compile(r'^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \[(\w+)\] \d+#\d+: (?:\*\d+ )?(.*)$')
KV = re.compile(r'(\w+)=("[^"]*"|\S+)')
MONTHS = {m: i for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'), 1)}
IP = re.compile(r'^(\d{1,3}(\.\d{1,3}){3}|[0-9a-f:]+:[0-9a-f:]*)$', re.I)
BOT = re.compile(r'bot\b|bot/|crawl|spider|slurp|scan|curl/|wget|python-|go-http|java/|okhttp|axios|node-fetch|libwww|'
                 r'httpclient|headless|phantom|monitor|uptime|health-check|preview|facebookexternalhit|zgrab|masscan', re.I)
PROBE = re.compile(r'(^|/)\.(env|git|svn|hg|aws|ssh|htaccess|htpasswd|DS_Store|vscode|idea)\b|wp-(admin|login|content|includes|json)|'
                   r'xmlrpc\.php|phpmyadmin|pma/|\.php\d?$|/cgi-bin/|/vendor/phpunit|/actuator|/boaform|/HNAP1|/owa/|'
                   r'/console/|/solr/|/manager/html|/\.well-known/security|\.(sql|bak|old|swp|tar|tgz|gz|zip|7z|rar|db|sqlite|ini|log)$', re.I)
API_ROOTS = {'api', 'graphql', 'rest', 'rpc', 'trpc', 'v1', 'v2', 'v3'}
ASSET = re.compile(r'\.(js|mjs|css|map|png|jpe?g|gif|svg|webp|avif|ico|woff2?|ttf|otf|eot|mp4|webm|mp3|json|txt|xml|pdf)$', re.I)
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
TOKENISH = re.compile(r'^(?=.*\d)(?=.*[A-Za-z])[A-Za-z0-9_\-=.]{20,}$')


def norm_path(raw):
    """'/api/pm/tasks/123/?x=1' -> '/api/pm/tasks/{id}/': no query, ids and tokens collapsed, bounded length."""
    path = raw.split('?', 1)[0].split('#', 1)[0] or '/'
    if not path.startswith('/'):
        return '(invalid)'
    parts = []
    for seg in path.split('/')[1:12]:
        if seg.isdigit():
            seg = '{id}'
        elif UUID.match(seg):
            seg = '{uuid}'
        elif TOKENISH.match(seg) and not ASSET.search(seg):
            seg = '{token}'
        elif len(seg) > 60:
            seg = seg[:40] + '…'
        parts.append(seg)
    if ASSET.search(path) and len(parts) >= 2 and parts[0] in ('assets', 'static', '_next', 'build'):
        parts = [parts[0], '*.' + parts[-1].rsplit('.', 1)[-1]]  # hashed bundle names: one row per type
    return '/' + '/'.join(parts)


def is_api(path):
    return path.split('/', 2)[1].lower() in API_ROOTS if path.startswith('/') and len(path) > 1 else False


def agent_name(ua):
    """A short family: bot names as they call themselves, else browser · OS."""
    if not ua or ua == '-':
        return '(none)'
    if BOT.search(ua):
        m = re.search(r'([A-Za-z][\w\-.]*(?:bot|crawler|spider|Slurp)[\w\-]*)', ua, re.I) or re.match(r'([\w\-.]+)', ua)
        return (m.group(1) if m else 'bot')[:40]
    browser = next((name for key, name in (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('SamsungBrowser', 'Samsung'), ('Firefox/', 'Firefox'),
                                           ('Chrome/', 'Chrome'), ('CriOS', 'Chrome'), ('Safari/', 'Safari')) if key in ua), 'Other')
    os_name = next((name for key, name in (('Android', 'Android'), ('iPhone', 'iOS'), ('iPad', 'iOS'), ('Windows', 'Windows'),
                                           ('Mac OS X', 'macOS'), ('Linux', 'Linux')) if key in ua), '')
    return f'{browser} · {os_name}' if os_name else browser


def access_time(text):
    """'20/Dec/2026:00:22:37 +0000' -> aware datetime, or None."""
    try:
        day, mon, rest = text.split('/', 2)
        year, hh, mm, ss_tz = rest.split(':', 3)
        ss, tz = ss_tz.split(' ')
        offset = (1 if tz[0] == '+' else -1) * (int(tz[1:3]) * 60 + int(tz[3:5]))
        return datetime(int(year), MONTHS[mon], int(day), int(hh), int(mm), int(ss),
                        tzinfo=dt_timezone(timedelta(minutes=offset))).astimezone(dt_timezone.utc)
    except (ValueError, KeyError, IndexError):
        return None


CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    '173.245.48.0/20', '103.21.244.0/22', '103.22.200.0/22', '103.31.4.0/22', '141.101.64.0/18', '108.162.192.0/18',
    '190.93.240.0/20', '188.114.96.0/20', '197.234.240.0/22', '198.41.128.0/17', '162.158.0.0/15', '104.16.0.0/13',
    '104.24.0.0/14', '172.64.0.0/13', '131.0.72.0/22', '2400:cb00::/32', '2606:4700::/32', '2803:f800::/32',
    '2405:b500::/32', '2405:8100::/32', '2a06:98c0::/29', '2c0f:f248::/32')]


def behind_cloudflare(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in CLOUDFLARE if net.version == addr.version)


def parse_access(line):
    m = ACCESS.match(line)
    if not m:
        return None
    at = access_time(m.group(2))
    if at is None:
        return None
    request = m.group(3).split(' ')
    method, path = (request[0][:10], request[1]) if len(request) >= 2 and request[1].startswith('/') else ('', '')
    extra = {k: v.strip('"') for k, v in KV.findall(m.group(8))}
    rt = None
    try:
        rt = float(extra['rt']) * 1000 if extra.get('rt', '-') not in ('-', '') else None
    except ValueError:
        pass
    ip = m.group(1)
    real = extra.get('cip', '-')
    via = ''
    if real not in ('-', '') and IP.match(real):
        ip, via = real, 'cloudflare'
    elif behind_cloudflare(ip):
        via = 'cloudflare-edge'  # the visitor's address is unknown: nginx logged Cloudflare's
    return {'ip': ip, 'via': via, 'at': at, 'method': method, 'path': path, 'status': int(m.group(4)),
            'bytes': int(m.group(5)) if m.group(5).isdigit() else 0, 'referer': m.group(6), 'agent': m.group(7),
            'host': extra.get('host'), 'ms': rt}


def parse_error(line):
    """nginx error.log: local time, level, message; the site from `, host: "…"` or `, server: …`."""
    m = ERROR.match(line)
    if not m:
        return None
    try:
        at = datetime.strptime(m.group(1), '%Y/%m/%d %H:%M:%S').astimezone().astimezone(dt_timezone.utc)
    except ValueError:
        return None
    msg = m.group(3)
    host = re.search(r', host: "([^"]+)"', msg) or re.search(r', server: ([^,\s]+)', msg)
    return {'at': at, 'level': m.group(2), 'host': host.group(1) if host else None, 'message': error_key(msg)}


def error_key(msg):
    """The message without the request specifics, so the same failure groups: client, numbers and paths collapsed."""
    msg = msg.split(', client:', 1)[0]
    msg = re.sub(r'"[^"]*"', '"…"', msg)
    msg = re.sub(r'\b\d+(\.\d+)*\b', 'N', msg)
    return probe.SECRETISH.sub('…', msg)[:180]


# ---------------------------------------------------------------- aggregation


def known_host(raw, known):
    host = (raw or '').lower().split(':', 1)[0].rstrip('.')[:255]
    if host in known:
        return host
    if IP.match(host):
        return host
    return '(other)' if host and host != '-' else ''


class Hours:
    """In-memory buckets for one read; `save` merges them into the database rows (under row locks)."""

    def __init__(self):
        self.rows = {}

    def get(self, host, at):
        key = (host, at.replace(minute=0, second=0, microsecond=0))
        row = self.rows.get(key)
        if row is None:
            row = self.rows[key] = {'n': Counter(), 'minutes': {}, 'top': {}}
        return row, f'{at.minute:02d}'

    def counter(self, row, name):
        return row['top'].setdefault(name, Counter())

    def add_access(self, rec, host):
        row, minute = self.get(host, rec['at'])
        n = row['n']
        path = norm_path(rec['path']) if rec['path'] else '(malformed)'
        status = rec['status']
        bot = bool(BOT.search(rec['agent']))
        probing = bool(rec['path'] and PROBE.search(rec['path'].split('?', 1)[0]))
        api = bool(rec['path']) and is_api(path)
        klass = f's{min(status // 100, 5)}xx' if status >= 200 else 's2xx'
        n['requests'] += 1
        n[klass] += 1
        n['bytes_out'] += rec['bytes']
        n['api'] += api
        n['bots'] += bot
        n['probes'] += probing
        m = row['minutes'].setdefault(minute, [0] * 8)  # requests, api, 2xx, 3xx, 4xx, 5xx, bytes, bots
        m[0] += 1
        m[1] += api
        m[2 + ('s2xx', 's3xx', 's4xx', 's5xx').index(klass)] += 1
        m[6] += rec['bytes']
        m[7] += bot
        top = lambda name: self.counter(row, name)  # noqa: E731
        top('ips')[rec['ip']] += 1
        if rec.get('via'):
            top('via')[rec['via']] += 1
        top('codes')[str(status)] += 1
        top('agents')[agent_name(rec['agent'])] += 1
        endpoint = f'{rec["method"]} {path}'
        if probing:
            top('probes')[path] += 1
            if 200 <= status < 300:
                top('exposed')[path] += 1
        elif api:
            top('api')[endpoint] += 1
        elif not ASSET.search(path):
            top('paths')[path] += 1
        if status >= 400 and not probing:
            top('errors')[f'{status} {endpoint}'] += 1
        ref = rec['referer']
        if ref and ref != '-':
            ref_host = (urlsplit(ref).hostname or '')[:100]
            if ref_host and ref_host != host and not ref_host.endswith('.' + host):
                top('refs')[ref_host] += 1
        if rec['ms'] is not None:
            n['timed'] += 1
            n['time_ms'] += int(rec['ms'])
            n['slow'] += rec['ms'] > SLOW_MS
            if not ASSET.search(path):
                s = row['top'].setdefault('slow', {})
                cur = s.setdefault(endpoint, [0, 0, 0])
                cur[0] += 1
                cur[1] += int(rec['ms'])
                cur[2] = max(cur[2], int(rec['ms']))

    def add_error(self, rec, host):
        if rec['level'] not in ('error', 'crit', 'alert', 'emerg'):
            return
        row, _minute = self.get(host, rec['at'])
        row['n']['nginx_errors'] += 1
        self.counter(row, 'nginx')[rec['message']] += 1

    @transaction.atomic
    def save(self):
        for host, hour in sorted(self.rows):  # one order everywhere: no deadlocks between concurrent readers
            new = self.rows[(host, hour)]
            try:
                with transaction.atomic():
                    TrafficBucket.objects.get_or_create(host=host, hour=hour)
            except IntegrityError:
                pass
            b = TrafficBucket.objects.select_for_update().get(host=host, hour=hour)
            for field, value in new['n'].items():
                setattr(b, field, getattr(b, field) + value)
            for minute, vals in new['minutes'].items():
                old = b.minutes.get(minute) or [0] * 8
                old = old + [0] * (8 - len(old))
                b.minutes[minute] = [a + c for a, c in zip(old, vals)]
            for name, counts in new['top'].items():
                b.top[name] = merge_top(name, b.top.get(name) or {}, counts)
            if 'ips' in new['top']:
                b.visitors = max(b.visitors, len(set(b.top['ips']) | set(new['top']['ips'])))
            b.save()


def merge_top(name, old, new):
    if name == 'slow':
        merged = {k: list(v) for k, v in old.items()}
        for k, (n, total, top) in new.items():
            cur = merged.setdefault(k, [0, 0, 0])
            merged[k] = [cur[0] + n, cur[1] + total, max(cur[2], top)]
        return dict(sorted(merged.items(), key=lambda kv: -kv[1][0])[:CAPS['slow']])
    merged = Counter(old)
    merged.update(new)
    return dict(merged.most_common(CAPS.get(name, CAP)))


# ---------------------------------------------------------------- reading the files


def _read_from(path, offset, limit):
    """(complete lines, bytes consumed) from `offset`, at most `limit` bytes, never splitting a line."""
    with open(path, 'rb') as f:
        f.seek(offset)
        data = f.read(limit)
    end = data.rfind(b'\n') + 1
    return data[:end].decode('utf-8', 'replace').splitlines(), end


def _cursor(path):
    try:
        with transaction.atomic():
            LogCursor.objects.get_or_create(path=path)
    except IntegrityError:
        pass


def read_source(path, source, known, oldest):
    """Read what's new in one file into the buckets and move its cursor, in one transaction. Returns lines read,
    or None when another reader holds the file."""
    _cursor(path)
    with transaction.atomic():
        cur = LogCursor.objects.select_for_update(skip_locked=True).filter(path=path).first()
        if cur is None:
            return None
        try:
            st = os.stat(path)
        except OSError:
            return 0
        chunks = []
        if cur.inode and cur.inode != st.st_ino:
            rotated = Path(f'{path}.1')
            try:
                if rotated.is_file() and os.stat(rotated).st_ino == cur.inode:
                    lines, _used = _read_from(rotated, cur.offset, MAX_READ)
                    chunks.append(lines)
            except OSError:
                pass
            cur.offset = 0
        elif st.st_size < cur.offset:  # truncated in place (copytruncate)
            cur.offset = 0
        try:
            lines, used = _read_from(path, cur.offset, MAX_READ)
        except OSError:
            return 0
        chunks.append(lines)
        cur.inode, cur.offset = st.st_ino, cur.offset + used
        single = next(iter(source['hosts'])) if len(source['hosts']) == 1 else ''
        hours = Hours()
        count = 0
        for line in (ln for chunk in chunks for ln in chunk):
            rec = parse_access(line) if source['kind'] == 'access' else parse_error(line)
            if rec is None or rec['at'] < oldest:
                continue
            count += 1
            if source['kind'] == 'access':
                if rec['host'] is not None:
                    cur.has_host = True
                if rec['ms'] is not None:
                    cur.has_timing = True
                hours.add_access(rec, known_host(rec['host'], known) if rec['host'] is not None else single)
            else:
                hours.add_error(rec, known_host(rec['host'], known) if rec['host'] else single)
        hours.save()
        cur.lines += count
        cur.save()
        return count


def ingest(alert=False):
    """Read every log's new lines. Cheap when nothing changed (a stat and a seek per file)."""
    from .services import nginx_domains
    known = set(nginx_domains())
    oldest = timezone.now() - timedelta(days=settings.SERVER_TRAFFIC_DAYS)
    total = 0
    for path, source in log_sources().items():
        try:
            total += read_source(path, source, known, oldest) or 0
        except PermissionError:
            continue
    cache.set('server:traffic:ingested', timezone.now().isoformat(), None)
    if alert:
        spikes()
    if cache.add('server:traffic:pruned', 1, 3600):
        TrafficBucket.objects.filter(hour__lt=oldest).delete()
    return total


def ingest_if_stale(seconds=20):
    """Fresh numbers for a page that's open, without hammering the disk when several people look."""
    if cache.add('server:traffic:fresh', 1, seconds):
        try:
            ingest()
        except Exception:  # a page view must not fail because a log couldn't be read
            cache.delete('server:traffic:fresh')


def spikes(window=5, min_errors=20, share=0.1):
    """Notify the server access list when a domain answers with many 5xx errors in the last few minutes (once an hour
    per domain)."""
    now = timezone.now()
    since = now - timedelta(minutes=window)
    counts = {}
    for b in TrafficBucket.objects.filter(hour__gte=since.replace(minute=0, second=0, microsecond=0)).only('host', 'hour', 'minutes'):
        for minute, vals in b.minutes.items():
            at = b.hour + timedelta(minutes=int(minute))
            if since <= at <= now:
                c = counts.setdefault(b.host, [0, 0])
                c[0] += vals[0]
                c[1] += vals[5] if len(vals) > 5 else 0
    from .services import access_holders
    from apps.notifications.services import push
    for host, (req, errors) in counts.items():
        if errors >= min_errors and errors >= share * req and cache.add(f'server:traffic:spike:{host}', 1, 3600):
            name = host or 'A site on the shared log'
            push(list(access_holders()), 'server_alert', f'{name}: {errors} server errors in {window} minutes',
                 f'{round(100 * errors / req)}% of {req} requests failed with 5xx. See Server health → Traffic.',
                 '/app/server?tab=traffic')


# ---------------------------------------------------------------- the report

NUM = ('requests', 'api', 's2xx', 's3xx', 's4xx', 's5xx', 'bots', 'probes', 'nginx_errors', 'bytes_out', 'timed', 'time_ms', 'slow')
MINUTE_FIELDS = ('requests', 'api', 's2xx', 's3xx', 's4xx', 's5xx', 'bytes_out', 'bots')


def _totals(buckets, start, end, precise):
    """Sum the numeric fields. With `precise`, the per-minute counts decide which minutes are in the window; the rest
    (timing, probes, nginx errors) come from the whole hours that overlap it."""
    t = dict.fromkeys(NUM, 0)
    for b in buckets:
        if not (start - timedelta(hours=1) < b['hour'] < end):
            continue
        for f in NUM:
            if not precise or f not in MINUTE_FIELDS:
                t[f] += b[f]
        if precise:
            for minute, vals in b['minutes'].items():
                at = b['hour'] + timedelta(minutes=int(minute))
                if start <= at < end:
                    vals = vals + [0] * (8 - len(vals))
                    for i, f in enumerate(MINUTE_FIELDS):
                        t[f] += vals[i]
    return t


def _summary(t):
    req = t['requests']
    return {**t, 'error_rate': round(100 * t['s5xx'] / req, 2) if req else None,
            'client_error_rate': round(100 * t['s4xx'] / req, 2) if req else None,
            'avg_ms': round(t['time_ms'] / t['timed']) if t['timed'] else None}


def _series(buckets, start, end, step):
    """Points every `step` minutes from `start` to now: requests, API, 4xx, 5xx."""
    slots = {}
    first = start.replace(second=0, microsecond=0)
    first -= timedelta(minutes=first.minute % step) if step < 60 else timedelta(minutes=first.minute)
    for b in buckets:
        if step >= 60:
            key = b['hour']
            if key >= first - timedelta(hours=1):
                s = slots.setdefault(key, [0, 0, 0, 0])
                for i, f in enumerate(('requests', 'api', 's4xx', 's5xx')):
                    s[i] += b[f]
            continue
        for minute, vals in b['minutes'].items():
            at = b['hour'] + timedelta(minutes=int(minute))
            if at < first:
                continue
            key = at - timedelta(minutes=at.minute % step)
            s = slots.setdefault(key, [0, 0, 0, 0])
            vals = vals + [0] * (8 - len(vals))
            s[0] += vals[0]
            s[1] += vals[1]
            s[2] += vals[4]
            s[3] += vals[5]
    points = []
    at = first
    while at <= end:
        s = slots.get(at, [0, 0, 0, 0])
        points.append({'at': at, 'requests': s[0], 'api': s[1], 's4xx': s[2], 's5xx': s[3]})
        at += timedelta(minutes=step)
    return points


def _merge_tops(rows, with_ips):
    merged = {}
    slow = {}
    for top in rows:
        for name, counts in top.items():
            if name == 'slow':
                for k, (n, total, mx) in counts.items():
                    cur = slow.setdefault(k, [0, 0, 0])
                    slow[k] = [cur[0] + n, cur[1] + total, max(cur[2], mx)]
            elif name != 'ips' or with_ips:
                merged.setdefault(name, Counter()).update(counts)
    out = {name: [{'key': k, 'count': n} for k, n in c.most_common(15)] for name, c in merged.items() if name != 'ips'}
    if with_ips:
        out['ips'] = [{'key': k, 'count': n} for k, n in merged.get('ips', Counter()).most_common(15)]
    out['slow'] = sorted(({'key': k, 'count': n, 'avg_ms': round(total / n), 'max_ms': mx} for k, (n, total, mx) in slow.items() if n >= 3),
                         key=lambda r: -r['avg_ms'])[:12]
    visitors = len(merged['ips']) if with_ips and 'ips' in merged else None
    return out, visitors


def report(hours=24, host=None):
    """Everything the Traffic tab shows for the last `hours`, optionally for one domain ('' = the shared log)."""
    from .services import is_down, nginx_domains
    hours = max(1, min(int(hours), 24 * settings.SERVER_TRAFFIC_DAYS))
    key = f'server:traffic:report:{hours}:{host}'
    hit = cache.get(key)
    if hit is not None:
        return hit
    now = timezone.now()
    start = now - timedelta(hours=hours)
    prev_start = start - timedelta(hours=hours)
    precise = hours <= 24
    with_ips = hours <= 48
    fields = ['host', 'hour', *NUM, 'visitors', *(['minutes'] if precise or hours <= 48 else [])]
    qs = TrafficBucket.objects.filter(hour__gt=prev_start - timedelta(hours=1)).order_by('hour')
    rows = list(qs.values(*fields))
    for r in rows:
        r.setdefault('minutes', {})
    cur_rows = [r for r in rows if r['hour'] > start - timedelta(hours=1)]
    prev_rows = [r for r in rows if r['hour'] <= start]

    # per domain: every configured site, plus whatever else showed up in the logs
    configured = nginx_domains()
    latest = HealthSample.objects.order_by('-at').values_list('domains', flat=True).first() or {}
    by_host = {}
    for r in cur_rows:
        by_host.setdefault(r['host'], []).append(r)
    prev_by_host = {}
    for r in prev_rows:
        prev_by_host.setdefault(r['host'], []).append(r)
    visitors_by_host = {}
    if with_ips:
        for h, ips in _ips_by_host(start).items():
            visitors_by_host[h] = len(ips)
    domains = []
    for h in sorted(set(configured) | set(by_host)):
        t = _summary(_totals(by_host.get(h, []), start, now, precise))
        p = _totals(prev_by_host.get(h, []), prev_start, start, precise)
        health = latest.get(h)
        spark = _series(by_host.get(h, []), now - timedelta(hours=min(hours, 24)), now, 60)
        domains.append({
            'host': h, 'configured': h in configured, 'ssl': configured.get(h, False), **t,
            'previous': p['requests'], 'visitors': visitors_by_host.get(h),
            'up': (not is_down(health)) if health else None, 'status': health[0] if health else None,
            'ms': health[1] if health else None,
            'spark': [s['requests'] for s in spark][-24:], 'spark_errors': [s['s5xx'] for s in spark][-24:],
        })
    domains.sort(key=lambda d: (-d['requests'], d['host']))

    sel = cur_rows if host is None else by_host.get(host, [])
    sel_prev = prev_rows if host is None else prev_by_host.get(host, [])
    totals = _summary(_totals(sel, start, now, precise))
    previous = _summary(_totals(sel_prev, prev_start, start, precise))
    top_rows = TrafficBucket.objects.filter(hour__gt=start - timedelta(hours=1), **({} if host is None else {'host': host}))
    tops, visitors = _merge_tops(top_rows.values_list('top', flat=True), with_ips)
    totals['visitors'] = visitors
    step = 1 if hours <= 3 else 5 if hours <= 24 else 15 if hours <= 48 else 60
    sources = []
    lsrc = log_sources()
    cursors = {c.path: c for c in LogCursor.objects.all()}
    for path, s in sorted(lsrc.items()):
        c = cursors.get(path)
        sources.append({'path': path, 'kind': s['kind'], 'hosts': sorted(s['hosts']), 'lines': c.lines if c else 0,
                        'has_host': bool(c and c.has_host), 'has_timing': bool(c and c.has_timing),
                        'read_at': c.updated_at if c else None})
    shared = [s for s in sources if s['kind'] == 'access' and len(s['hosts']) != 1 and not s['has_host'] and s['lines']]
    data = {
        'hours': hours, 'host': host, 'start': start, 'now': now, 'step': step,
        'totals': totals, 'previous': previous,
        'series': _series(sel, start, now, step),
        'domains': domains, 'top': tops, 'sources': sources,
        'needs_host_format': bool(shared), 'has_timing': any(s['has_timing'] for s in sources),
        'cloudflare_edge': sum(v['count'] for v in tops.get('via', []) if v['key'] == 'cloudflare-edge'),
        'ingested_at': cache.get('server:traffic:ingested') or
        LogCursor.objects.aggregate(t=Max('updated_at'))['t'],
        'first_data': TrafficBucket.objects.order_by('hour').values_list('hour', flat=True).first(),
    }
    cache.set(key, data, 15 if hours <= 24 else 60)
    return data


def _ips_by_host(start):
    out = {}
    for h, top in TrafficBucket.objects.filter(hour__gt=start - timedelta(hours=1)).values_list('host', 'top'):
        out.setdefault(h, set()).update((top or {}).get('ips', {}))
    return out


def nginx_error_groups(hours):
    """nginx's own errors (upstream refused, timeouts, …) per domain and message, for the Errors tab."""
    start = timezone.now() - timedelta(hours=hours)
    groups = Counter()
    for h, top in TrafficBucket.objects.filter(hour__gt=start - timedelta(hours=1), nginx_errors__gt=0).values_list('host', 'top'):
        for msg, n in (top or {}).get('nginx', {}).items():
            groups[(h, msg)] += n
    total = TrafficBucket.objects.filter(hour__gt=start - timedelta(hours=1)).aggregate(n=Sum('nginx_errors'))['n'] or 0
    return {'total': total, 'groups': [{'host': h, 'message': m, 'count': n} for (h, m), n in groups.most_common(40)]}
