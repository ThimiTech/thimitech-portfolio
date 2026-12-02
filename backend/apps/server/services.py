"""Server health: services (systemd units), hosted domains, disk per project, Claude's footprint, and history.

Which units are shown: every service whose unit file an admin put in /etc/systemd/system (the hosted apps), plus
SERVER_EXTRA_UNITS (nginx, postgres clusters, redis, docker), minus SERVER_HIDDEN_UNITS. Only those can be operated.
Stopping the units this site itself needs (its own web service, nginx, postgres, redis) is refused; restarting
them is allowed."""
import fnmatch
import http.client
import os
import re
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from . import probe
from .models import DiskSnapshot, HealthSample, ServerAccess, ServerAction

UNIT_DIR = Path('/etc/systemd/system')
INFRA = ('nginx.service', 'redis-server.service', 'postgresql@*.service', 'postgresql.service')
UNIT_NAME = re.compile(r'^[A-Za-z0-9@_.:\-]{1,200}\.service$')
OPERATIONS = ('start', 'stop', 'restart', 'reload')


# ---------------------------------------------------------------- access

def has_access(user):
    return bool(user and user.is_authenticated and user.is_active and getattr(user, 'role', '') != 'agent'
                and ServerAccess.objects.filter(user=user).exists())


def can_manage_access(user):
    return bool(user and user.is_authenticated and user.role == 'super_admin')


def access_holders():
    from django.contrib.auth import get_user_model
    return get_user_model().objects.filter(server_access__isnull=False, is_active=True)


# ---------------------------------------------------------------- units

def own_unit():
    cg = probe.cgroup_of(os.getpid())
    name = cg.rsplit('/', 1)[-1] if cg else ''
    return name if name.endswith('.service') else ''


def discover():
    """Unit names to show, cached for a minute (unit files rarely change)."""
    names = cache.get('server:units')
    if names is not None:
        return names
    hidden = settings.SERVER_HIDDEN_UNITS
    found = set()
    if UNIT_DIR.is_dir():
        found = {p.name for p in UNIT_DIR.glob('*.service') if p.is_file() and not p.is_symlink() and '@.' not in p.name
                 and not any(fnmatch.fnmatch(p.name, h) for h in hidden)}
    patterns = [u for u in settings.SERVER_EXTRA_UNITS if u]
    if patterns and probe.has_systemd():  # named explicitly: shown even if a hidden pattern matches
        found |= {n for n in probe.list_units(patterns) if n not in hidden}
    names = sorted(n for n in found if UNIT_NAME.match(n))
    cache.set('server:units', names, 60)
    return names


def protected(unit, own=None):
    own = own if own is not None else own_unit()
    return unit == own or any(fnmatch.fnmatch(unit, p) for p in INFRA)


def project_of(path):
    """The hosted project directory a unit works in (`/root/webapps/splitup/apps/api` -> `splitup`)."""
    if not path:
        return ''
    for root in settings.SERVER_PROJECT_ROOTS:
        root = root.rstrip('/') + '/'
        if path.startswith(root):
            return path[len(root):].split('/', 1)[0]
    return ''


def when(value):
    """systemd timestamps ("Wed 2026-12-02 09:10:24 UTC") -> ISO, or None."""
    if not value or value == 'n/a':
        return None
    try:
        parts = value.split()
        if parts[-1] != 'UTC':
            return None
        return datetime.strptime(' '.join(parts[1:3]), '%Y-%m-%d %H:%M:%S').replace(tzinfo=dt_timezone.utc).isoformat()
    except (ValueError, IndexError):
        return None


def units_state(cpu=None):
    """One row per unit: state, memory, CPU % (when a CPU window was taken), restarts, project."""
    names = discover()
    own = own_unit()
    rows = []
    for row in probe.show(names):
        unit = row.get('Id', '')
        if unit not in names:
            continue
        cg = row.get('ControlGroup', '')
        use = probe.cgroup_usage(cg) if cg else None
        rows.append({
            'unit': unit, 'description': row.get('Description', ''),
            'state': row.get('ActiveState', ''), 'sub': row.get('SubState', ''), 'enabled': row.get('UnitFileState', ''),
            'result': row.get('Result', ''), 'pid': int(row.get('MainPID') or 0) or None,
            'restarts': int(row.get('NRestarts') or 0),
            'since': when(row.get('ActiveEnterTimestamp') if row.get('ActiveState') == 'active' else row.get('InactiveEnterTimestamp')),
            'memory': use['memory'] if use else 0, 'tasks': use['tasks'] if use else 0,
            'cpu_pct': round((cpu or {}).get(cg, 0.0), 1) if cpu is not None else None,
            'project': project_of(row.get('WorkingDirectory', '')),
            'protected': protected(unit, own), 'own': unit == own, 'can_reload': row.get('CanReload') == 'yes',
            'cgroup': cg,
        })
    return rows


def operate(user, unit, operation):
    """Start / stop / restart / reload one listed unit. `--no-block`: the request returns at once (restarting this
    site's own service would otherwise kill the request doing it)."""
    from rest_framework.exceptions import ValidationError
    if operation not in OPERATIONS:
        raise ValidationError({'operation': f'Use one of: {", ".join(OPERATIONS)}.'})
    if unit not in discover():
        raise ValidationError({'unit': 'That service is not on the list.'})
    if operation == 'stop' and protected(unit):
        raise ValidationError({'unit': 'This service keeps the workspace itself running, so it can be restarted but not stopped from here.'})
    if not probe.has_systemd():
        raise ValidationError('systemd is not available on this machine.')
    ok, out = probe.systemctl(operation, '--no-block', '--', unit)
    cache.delete('server:units')
    return ServerAction.objects.create(user=user, unit=unit, operation=operation, succeeded=ok, output=out[:2000])


def logs(unit, lines=80):
    """The unit's last journal lines (for "why did it fail")."""
    if unit not in discover():
        return ''
    try:
        p = subprocess.run(['journalctl', '-u', unit, '-n', str(lines), '--no-pager', '-o', 'short-iso'],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    return probe.SECRETISH.sub('…', p.stdout[-20000:])


# ---------------------------------------------------------------- domains

SERVER_NAME = re.compile(r'(?:^|[;{])\s*server_name\s+([^;]+);', re.M)
LISTEN_SSL = re.compile(r'(?:^|[;{])\s*listen\s+[^;]*\b(443|ssl)\b[^;]*;', re.M)
COMMENT = re.compile(r'#[^\n]*')
HOSTNAME = re.compile(r'^(?=.{1,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$')


def nginx_domains():
    """{host: ssl} for every server_name in the enabled nginx sites (no wildcards, IPs or "_")."""
    found = {}
    site_dir = Path(settings.SERVER_NGINX_SITES)
    for f in sorted(site_dir.iterdir()) if site_dir.is_dir() else ():
        text = COMMENT.sub('', probe.read(f))
        # split into server blocks well enough: each server_name belongs to the listen lines around it
        for block in re.split(r'\bserver\s*\{', text)[1:]:
            ssl_block = bool(LISTEN_SSL.search(block))
            for m in SERVER_NAME.finditer(block):
                for host in m.group(1).split():
                    host = host.lower().strip()
                    if HOSTNAME.match(host):
                        found[host] = found.get(host, False) or ssl_block
    return found


def check_domain(host, use_ssl, timeout=6):
    """[HTTP status (0 = unreachable), ms, certificate days left, error]."""
    start = time.monotonic()
    days, error = None, ''
    try:
        if use_ssl:
            conn = http.client.HTTPSConnection(host, 443, timeout=timeout, context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(host, 80, timeout=timeout)
        conn.request('HEAD', '/', headers={'User-Agent': 'server-health-check'})
        resp = conn.getresponse()
        status = resp.status
        if use_ssl and conn.sock:
            cert = conn.sock.getpeercert()
            if cert and cert.get('notAfter'):
                days = int((ssl.cert_time_to_seconds(cert['notAfter']) - time.time()) // 86400)
        conn.close()
    except ssl.SSLCertVerificationError as e:
        status, error = 0, f'certificate: {e.verify_message or e}'[:200]
    except (OSError, http.client.HTTPException) as e:
        status, error = 0, (str(e) or type(e).__name__)[:200]
    return [status, int((time.monotonic() - start) * 1000), days, error]


def check_domains():
    hosts = nginx_domains()
    if not hosts:
        return {}
    with ThreadPoolExecutor(max_workers=min(8, len(hosts))) as pool:
        results = dict(zip(hosts, pool.map(lambda h: check_domain(h, hosts[h]), hosts)))
    return results


def is_down(result):
    return not result or result[0] == 0 or result[0] >= 500


def domain_report(fresh=False):
    """Latest result per domain plus uptime over the last 24 h and 7 days (from the 5-minute samples)."""
    latest = None
    if fresh:
        latest = cache.get('server:domains')
        if latest is None:
            latest = check_domains()
            cache.set('server:domains', latest, 30)
    since7 = timezone.now() - timedelta(days=7)
    since1 = timezone.now() - timedelta(days=1)
    samples = list(HealthSample.objects.filter(at__gte=since7).order_by('at').values_list('at', 'domains'))
    if latest is None:
        latest = samples[-1][1] if samples else {}
    checked_at = timezone.now() if fresh else (samples[-1][0] if samples else None)
    hosts = nginx_domains()
    rows = []
    for host in sorted(set(hosts) | set(latest)):
        r = latest.get(host)
        week = [s[1][host] for s in samples if host in s[1]]
        day = [d[host] for at, d in samples if at >= since1 and host in d]
        last_down = next((at for at, d in reversed(samples) if host in d and is_down(d[host])), None)
        rows.append({
            'host': host, 'ssl': hosts.get(host, False), 'configured': host in hosts,
            'status': r[0] if r else None, 'ms': r[1] if r else None, 'cert_days': r[2] if r else None,
            'error': r[3] if r else '', 'up': not is_down(r) if r else None,
            'uptime_24h': uptime(day), 'uptime_7d': uptime(week), 'last_down': last_down,
            'history': [0 if is_down(x) else 1 for x in day[-48:]],
        })
    return {'checked_at': checked_at, 'domains': rows}


def uptime(results):
    return round(100.0 * sum(1 for r in results if not is_down(r)) / len(results), 2) if results else None


# ---------------------------------------------------------------- disk

def disk_targets():
    """Each project directory, plus the extra directories (worktrees, backups, Claude's runtime, logs, databases)."""
    targets = []
    for root in settings.SERVER_PROJECT_ROOTS:
        r = Path(root)
        if r.is_dir():
            targets += sorted(str(p) for p in r.iterdir() if p.is_dir() and not p.is_symlink())
    extras = [*settings.SERVER_EXTRA_DIRS, settings.AI_RUNTIME_DIR, '/var/log', '/var/lib/postgresql', '/var/lib/docker']
    targets += [d for d in extras if d and Path(d).is_dir() and d not in targets]
    return targets


def scan_disk(user=None):
    """`du` at the lowest CPU and IO priority. Takes minutes on a big disk, so it runs in Celery, 4x a day or on request."""
    if not cache.add('server:disk:running', 1, 3600):
        return None
    started = time.monotonic()
    try:
        targets = disk_targets()
        cmd = ['du', '-sx', '--block-size=1', '--', *targets]
        if os.name == 'posix':
            cmd = ['nice', '-n', '19', 'ionice', '-c', '3', *cmd] if Path('/usr/bin/ionice').exists() else ['nice', '-n', '19', *cmd]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=3000)
            out = p.stdout
        except (OSError, subprocess.SubprocessError):
            out = ''
        rows = []
        for line in out.splitlines():
            size, _, path = line.partition('\t')
            if size.isdigit():
                rows.append({'path': path, 'bytes': int(size), 'project': project_of(path + '/')})
        rows.sort(key=lambda r: -r['bytes'])
        snap = DiskSnapshot.objects.create(rows=rows, seconds=round(time.monotonic() - started, 1), requested_by=user)
        stale = list(DiskSnapshot.objects.order_by('-at').values_list('pk', flat=True)[40:])
        DiskSnapshot.objects.filter(pk__in=stale).delete()
        return snap
    finally:
        cache.delete('server:disk:running')


def disk_scanning():
    return bool(cache.get('server:disk:running'))


# ---------------------------------------------------------------- Claude

def ai_report(cpu=None, table=None):
    """Claude's footprint: the slice total, each running session/chat, queued work, and Claude processes outside
    the workspace (terminal and IDE sessions people run on the server)."""
    from apps.ai import isolation
    from apps.ai.models import AgentEvent, AgentRun, AISettings, ChatConversation
    s = AISettings.load()
    table = table if table is not None else probe.processes()
    slice_cg = isolation.slice_cgroup()
    isolated = isolation.enabled()
    # isolated but no session started since boot: the slice doesn't exist yet, which means zero
    total = (probe.cgroup_usage(slice_cg) or {'memory': 0, 'cpu_usec': 0, 'oom_kills': 0}) if isolated else None
    sessions = []
    known = set()
    runs = AgentRun.objects.filter(status=AgentRun.Status.RUNNING).select_related('project', 'task')
    for run in runs:
        use = isolation.usage(run.pid, table) or {}
        if use.get('cgroup'):
            known.add(use['cgroup'])
        last = AgentEvent.objects.filter(run=run).order_by('-id').values_list('created_at', flat=True).first()
        sessions.append({'kind': 'agent', 'id': run.pk, 'title': run.title, 'project': run.project.name,
                         'task_key': f'{run.project.key}-{run.task_id}' if run.task_id else None,
                         'link': f'/app/ai/sessions/{run.pk}', 'started_at': run.started_at, 'last_activity': last,
                         'pid': run.pid, **usage_row(use, cpu)})
    for conv in ChatConversation.objects.filter(status='running').select_related('user'):
        use = isolation.usage(conv.pid, table) or {}
        if use.get('cgroup'):
            known.add(use['cgroup'])
        sessions.append({'kind': 'chat', 'id': conv.pk, 'title': f'Chat · {conv.user.full_name}', 'project': '',
                         'task_key': None, 'link': None, 'started_at': conv.updated_at, 'last_activity': conv.updated_at,
                         'pid': conv.pid, **usage_row(use, cpu)})
    # scopes in the slice that no running session owns (a runner that hung after its row was closed)
    orphans = []
    sdir = probe.cgroup_dir(slice_cg)
    if sdir and sdir.is_dir():
        for child in sdir.iterdir():
            cg = f'{slice_cg}/{child.name}'
            if child.is_dir() and child.name.endswith('.scope') and cg not in known:
                use = probe.cgroup_usage(cg)
                if use and use['tasks']:
                    orphans.append({'scope': child.name, **usage_row({**use, 'cgroup': cg}, cpu)})
    # Claude Code started by people (terminal, IDE) is theirs: shown, never touched
    ours = {p for x in sessions if x.get('pid') for p in probe.descendants(x['pid'], table)}
    others = []
    for pid, (ppid, _t, _rss, comm) in table.items():
        if comm == 'claude' and pid not in ours and table.get(ppid, (0, 0, 0, ''))[3] != 'claude' \
                and not isolation.in_slice(probe.cgroup_of(pid)):
            tree = probe.descendants(pid, table)
            others.append({'pid': pid, 'memory': sum(table[p][2] for p in tree), 'tasks': len(tree),
                           'cpu_pct': round(sum(cpu.get(p, 0) for p in tree), 1) if isinstance(cpu, dict) else None,
                           'age': probe.started_seconds_ago(pid), 'command': probe.cmdline(pid, 100)})
    others.sort(key=lambda o: -o['memory'])
    mem = probe.meminfo() if probe.available() else {'available': 0, 'total': 0}
    return {
        'isolated': isolated, 'slice': settings.AI_SLICE,
        'memory': total['memory'] if total else sum(x.get('memory') or 0 for x in sessions),
        'cpu_pct': round(cpu.get(slice_cg, 0.0), 1) if isinstance(cpu, dict) and total is not None else None,
        'oom_kills': total['oom_kills'] if total else 0,
        'sessions': sessions, 'orphans': orphans, 'others': others[:10],
        'queued': AgentRun.objects.filter(status=AgentRun.Status.QUEUED).count(),
        'waiting': AgentRun.objects.filter(status=AgentRun.Status.WAITING).count(),
        'memory_ok': mem['available'] >= s.min_free_mb * isolation.MB if mem['total'] else True,
        'deferred_at': isolation.deferred_at(),
        'limits': limits(s),
    }


def usage_row(use, cpu):
    cg = use.get('cgroup')
    pct = None
    if isinstance(cpu, dict) and cg and cg in cpu:
        pct = round(cpu[cg], 1)
    return {'memory': use.get('memory'), 'tasks': use.get('tasks'), 'limit': use.get('limit'),
            'isolated': bool(use.get('isolated')), 'cpu_pct': pct, 'oom_kills': use.get('oom_kills', 0)}


LIMIT_FIELDS = {'memory_max_mb': (512, 65536), 'run_memory_max_mb': (256, 32768), 'cpu_weight': (1, 100),
                'min_free_mb': (0, 32768), 'max_parallel_runs': (1, 10), 'max_parallel_chats': (1, 20)}


def limits(s):
    return {k: getattr(s, k) for k in LIMIT_FIELDS}


def set_limits(data):
    from rest_framework.exceptions import ValidationError
    from apps.ai import isolation
    from apps.ai.models import AISettings
    s = AISettings.load()
    errors = {}
    for key, (lo, hi) in LIMIT_FIELDS.items():
        if key not in data:
            continue
        value = data[key]
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            errors[key] = f'A whole number from {lo} to {hi}.'
        else:
            setattr(s, key, value)
    if s.run_memory_max_mb > s.memory_max_mb:
        errors['run_memory_max_mb'] = 'One session cannot have more than all of them together.'
    if errors:
        raise ValidationError(errors)
    s.save()
    isolation.apply_limits(s)
    return limits(s)


def kill_ai(user, kind, pk):
    """Force-stop a session or chat whose graceful stop didn't take."""
    from rest_framework.exceptions import NotFound
    from apps.ai import isolation, runner
    from apps.ai.models import AgentRun, ChatConversation
    model = AgentRun if kind == 'agent' else ChatConversation
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise NotFound()
    ok = isolation.kill(obj.pid)
    who = user.full_name or user.email
    with transaction.atomic():
        if kind == 'agent' and obj.status in (AgentRun.Status.RUNNING, AgentRun.Status.QUEUED):
            runner.fail(obj, f'Force-stopped from Server health by {who}.')
            transaction.on_commit(runner.start_queued)
        elif kind == 'chat':
            ChatConversation.objects.filter(pk=pk).update(status='error', error='Stopped from Server health.', pid=None)
    label = f'{"session" if kind == "agent" else "chat"} {pk}'
    return ServerAction.objects.create(user=user, unit=label, operation=ServerAction.Operation.KILL_AI, succeeded=ok,
                                       output='' if ok else 'No process was running.')


def kill_scope(user, scope):
    """Kill an orphaned scope in Claude's slice (nothing else can be named here)."""
    from rest_framework.exceptions import ValidationError
    from apps.ai import isolation
    if not re.match(r'^[A-Za-z0-9_\-.]+\.scope$', scope):
        raise ValidationError({'scope': 'Not a scope.'})
    ok = probe.kill_cgroup(f'{isolation.slice_cgroup()}/{scope}')
    return ServerAction.objects.create(user=user, unit=scope, operation=ServerAction.Operation.KILL_AI, succeeded=ok)


# ---------------------------------------------------------------- now and history

def host_now(cpu_pct=None):
    mem = probe.meminfo()
    return {
        'cpu_pct': cpu_pct, 'cpus': probe.cpu_count(), 'load': probe.loadavg(), 'uptime': probe.uptime(), 'memory': mem,
        'pressure': {k: probe.pressure(k) for k in ('memory', 'cpu', 'io')}, 'disks': probe.disks(),
    }


def top_processes(table, cpu, units, n=15):
    """The heaviest processes by memory, and by CPU, with the unit they belong to. Command lines are masked."""
    rows = {}
    by_mem = sorted(table, key=lambda p: -table[p][2])[:n]
    by_cpu = sorted(cpu, key=lambda p: -cpu[p])[:n // 2]
    for pid in [*by_mem, *by_cpu]:
        if pid in rows or pid not in table:
            continue
        cg = probe.cgroup_of(pid)
        name = table[pid][3]
        if name in ('MainThread', 'node-MainThread') or not name:  # Node renames its main thread
            argv0 = probe.read(probe.PROC / str(pid) / 'cmdline').split('\x00', 1)[0]
            name = argv0.rsplit('/', 1)[-1] or name
        rows[pid] = {'pid': pid, 'name': name, 'memory': table[pid][2], 'cpu_pct': round(cpu.get(pid, 0.0), 1),
                     'unit': cg.rsplit('/', 1)[-1] if cg else '', 'command': probe.cmdline(pid),
                     'age': probe.started_seconds_ago(pid)}
    return sorted(rows.values(), key=lambda r: -r['memory'])


def live():
    """Everything the page shows now, from one ~0.4 s CPU window."""
    from apps.ai import isolation
    units = units_state() if probe.has_systemd() else []
    groups = [u['cgroup'] for u in units if u['cgroup']]
    if isolation.enabled():
        groups.append(isolation.slice_cgroup())
        sdir = probe.cgroup_dir(isolation.slice_cgroup())
        if sdir and sdir.is_dir():
            groups += [f'{isolation.slice_cgroup()}/{c.name}' for c in sdir.iterdir() if c.name.endswith('.scope')]
    host_cpu, group_cpu, proc_cpu, table = probe.cpu_window(0.4, groups)
    for u in units:
        u['cpu_pct'] = round(group_cpu.get(u['cgroup'], 0.0), 1)
    cpu = {**group_cpu, **proc_cpu}
    return {
        'at': timezone.now(), 'host': host_now(host_cpu), 'services': units,
        'processes': top_processes(table, proc_cpu, units),
        'ai': ai_report(cpu=cpu, table=table),
        'systemd': probe.has_systemd(),
    }


def history(hours=24, unit=None):
    """Samples over the window, at most ~300 points (evenly thinned)."""
    hours = max(1, min(int(hours), 24 * settings.SERVER_HISTORY_DAYS))
    qs = HealthSample.objects.filter(at__gte=timezone.now() - timedelta(hours=hours)).order_by('at')
    fields = ['at', 'cpu_pct', 'load1', 'mem_total', 'mem_used', 'swap_used', 'disk_used', 'disk_total', 'mem_pressure',
              'cpu_pressure', 'io_pressure', 'ai_mem', 'ai_cpu_pct', 'ai_running']
    rows = list(qs.values(*fields, *(['services'] if unit else [])))
    step = max(1, len(rows) // 300)
    rows = rows[::step]
    if unit:
        for r in rows:
            r['unit'] = r.pop('services', {}).get(unit)
    return {'hours': hours, 'points': rows}


# ---------------------------------------------------------------- sampling (Celery beat, every 5 minutes)

def sample():
    from apps.ai import isolation
    prev = HealthSample.objects.order_by('-at').first()
    prev_usec = (prev.cpu_usec if prev else {}) or {}
    elapsed = (timezone.now() - prev.at).total_seconds() if prev else 0
    units = units_state() if probe.has_systemd() else []
    usec, services = {}, {}
    for u in units:
        use = probe.cgroup_usage(u['cgroup']) if u['cgroup'] else None
        if not use:
            continue
        usec[u['unit']] = use['cpu_usec']
        pct = None
        if elapsed > 0 and u['unit'] in prev_usec and use['cpu_usec'] >= prev_usec[u['unit']]:
            pct = round((use['cpu_usec'] - prev_usec[u['unit']]) / 1e6 / elapsed * 100, 1)
        services[u['unit']] = [use['memory'], pct]
    busy, total = probe.cpu_times()
    usec['_host'] = [busy, total]
    cpu_pct = 0.0
    if prev_usec.get('_host') and total > prev_usec['_host'][1]:
        cpu_pct = round(100.0 * (busy - prev_usec['_host'][0]) / (total - prev_usec['_host'][1]), 1)
    ai_mem, ai_cpu = 0, 0.0
    ai_use = probe.cgroup_usage(isolation.slice_cgroup()) if isolation.enabled() else None
    if ai_use:
        ai_mem = ai_use['memory']
        usec['_ai'] = ai_use['cpu_usec']
        if elapsed > 0 and '_ai' in prev_usec and ai_use['cpu_usec'] >= prev_usec['_ai']:
            ai_cpu = round((ai_use['cpu_usec'] - prev_usec['_ai']) / 1e6 / elapsed * 100, 1)
    else:
        from apps.ai.models import AgentRun, ChatConversation
        table = probe.processes()
        pids = [*AgentRun.objects.filter(status='running').values_list('pid', flat=True),
                *ChatConversation.objects.filter(status='running').values_list('pid', flat=True)]
        ai_mem = sum((isolation.usage(p, table) or {}).get('memory') or 0 for p in pids if p)
    from apps.ai.models import AgentRun, ChatConversation
    mem = probe.meminfo()
    root = next((d for d in probe.disks() if d['mount'] == '/'), None) or (probe.disks() or [{}])[0]
    pressure = {k: probe.pressure(k).get('some', {}).get('avg60', 0.0) for k in ('memory', 'cpu', 'io')}
    row = HealthSample.objects.create(
        cpu_pct=cpu_pct, load1=probe.loadavg()[0], mem_total=mem['total'], mem_used=mem['used'], swap_used=mem['swap_used'],
        disk_total=root.get('total', 0), disk_used=root.get('used', 0),
        mem_pressure=pressure['memory'], cpu_pressure=pressure['cpu'], io_pressure=pressure['io'],
        ai_mem=ai_mem, ai_cpu_pct=ai_cpu,
        ai_running=AgentRun.objects.filter(status='running').count() + ChatConversation.objects.filter(status='running').count(),
        services=services, domains=check_domains(), cpu_usec=usec,
        failed_units=[u['unit'] for u in units if u['state'] == 'failed'],
    )
    alert(prev, row)
    HealthSample.objects.filter(at__lt=timezone.now() - timedelta(days=settings.SERVER_HISTORY_DAYS)).delete()
    ServerAction.objects.filter(created_at__lt=timezone.now() - timedelta(days=180)).delete()
    return row


def alert(prev, now):
    """Tell the server access list when something changes for the worse (or recovers). Only on transitions, and a
    domain counts as down after two failed checks in a row, so one slow answer doesn't page anyone."""
    if prev is None:
        return
    before = HealthSample.objects.filter(at__lt=prev.at).order_by('-at').first()
    messages = []
    for host, r in now.domains.items():
        down_now = is_down(r) and is_down(prev.domains.get(host))
        down_before = is_down(prev.domains.get(host)) and bool(before) and is_down(before.domains.get(host))
        if host not in prev.domains:
            continue
        if down_now and not down_before:
            messages.append((f'{host} is down', r[3] or f'HTTP {r[0]}'))
        elif not is_down(r) and down_before:
            messages.append((f'{host} is back up', f'HTTP {r[0]} in {r[1]} ms'))
        elif r[2] is not None and r[2] < 10 and (prev.domains.get(host) or [0, 0, None])[2] in (None, 10):
            messages.append((f'{host}: certificate expires in {r[2]} days', 'Renew it (certbot renew).'))
    for unit in set(now.failed_units) - set(prev.failed_units):
        messages.append((f'{unit} failed', 'Open Server health to see its log and restart it.'))
    if now.disk_total and prev.disk_total:
        if now.disk_used / now.disk_total >= 0.9 > prev.disk_used / prev.disk_total:
            messages.append(('Disk is over 90% full', f'{(now.disk_total - now.disk_used) // 1024 ** 3} GB left.'))
    if now.mem_pressure >= 20 > prev.mem_pressure:
        messages.append(('The server is short of memory', f'Tasks were stalled {now.mem_pressure:.0f}% of the last minute.'))
    if not messages:
        return
    from apps.notifications.services import push
    people = list(access_holders())
    for title, body in messages[:6]:
        push(people, 'server_alert', title, body, '/app/server')


def attention_count():
    """For the shell badge: failed services + domains down in the latest sample."""
    last = HealthSample.objects.order_by('-at').values('failed_units', 'domains').first()
    if not last:
        return 0
    return len(last['failed_units']) + sum(1 for r in last['domains'].values() if is_down(r))
