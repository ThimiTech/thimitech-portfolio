"""Errors and exceptions of the hosted apps, from their systemd journals (whatever they print to stderr lands there).

Nothing is stored: each request reads the journal of the listed services for the window (`journalctl -o json`,
newest `MAX_LINES` lines), keeps the error lines (priority err or worse, Python/Node exception lines, ERROR/FATAL/
panic) and groups them by service and a normalised message, so a thousand copies of one failure are one row with a
count, first/last seen, an hourly count, and the latest sample with the lines that led up to it (the traceback).
Secrets in log text are masked as in the service logs view."""
import json
import re
import subprocess
from collections import deque
from datetime import datetime, timedelta, timezone as dt_timezone

from django.core.cache import cache
from django.utils import timezone

from . import probe

MAX_LINES = 30000
ERRORISH = re.compile(
    r'\b(?:[A-Z]\w*)?(?:Error|Exception|Exit|Interrupt|Fault)\b(?::|$)|\bERROR\b|\bCRITICAL\b|\bFATAL\b|\bpanic:|'
    r'Unhandled|uncaught|Segmentation fault|Out of memory|Killed process|\bfailed with result\b|\bMain process exited\b')
NOT_ERROR = re.compile(r'^\s*(Traceback \(most recent call last\):|File ")|\b(level|severity)=(info|debug)\b|"(GET|POST|PUT|PATCH|DELETE|HEAD) ')


SECRET_KV = re.compile(r'(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|authorization|cookie|dsn)\b(["\']?\s*[:=]\s*)(["\']?)[^\s"\',;&]+')


def mask(text):
    """Values that look like credentials never leave the server: key=value secrets and long token-like strings."""
    return probe.SECRETISH.sub('…', SECRET_KV.sub(r'\1\2\3…', text))


def message_text(raw):
    if isinstance(raw, list):  # journald sends non-UTF-8 messages as byte arrays
        try:
            return bytes(raw).decode('utf-8', 'replace')
        except (TypeError, ValueError):
            return ''
    return raw if isinstance(raw, str) else ''


def group_key(msg):
    """Collapse what varies between copies of the same failure: numbers, hex, ids, quoted values, timestamps."""
    msg = re.sub(r'^\S*\d{4}-\d\d-\d\d[T ][\d:.,]+\S*\s*', '', mask(msg.strip()))
    msg = re.sub(r'\[[^\]]*\d[^\]]*\]', '[…]', msg)
    msg = re.sub(r'"[^"]{0,200}"|\'[^\']{0,200}\'', '"…"', msg)
    msg = re.sub(r'0x[0-9a-fA-F]+|\b[0-9a-f]{8,}\b|\b\d+(\.\d+)*\b', 'N', msg)
    return msg[:200]


def is_error(msg, priority):
    if priority is not None and priority <= 3:
        return True
    return bool(ERRORISH.search(msg)) and not NOT_ERROR.search(msg)


def read_journal(units, hours):
    since = int((timezone.now() - timedelta(hours=int(hours))).timestamp())
    cmd = ['journalctl', '--no-pager', '-o', 'json', f'--since=@{since}', '-n', str(MAX_LINES),
           '--output-fields=MESSAGE,PRIORITY,_SYSTEMD_UNIT,UNIT']
    for u in units:
        cmd += ['-u', u]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0 and not p.stdout:
        return None
    return p.stdout.splitlines()


def scan(lines, units):
    """Journal JSON lines -> groups. Pure, so it's tested without a journal."""
    groups = {}
    recent = {}
    per_unit = {}
    hourly = {}
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        unit = e.get('_SYSTEMD_UNIT') or e.get('UNIT') or ''
        if units and unit not in units:
            continue
        msg = message_text(e.get('MESSAGE'))
        if not msg:
            continue
        ctx = recent.setdefault(unit, deque(maxlen=14))
        try:
            prio = int(e.get('PRIORITY')) if e.get('PRIORITY') is not None else None
        except (TypeError, ValueError):
            prio = None
        try:
            at = datetime.fromtimestamp(int(e['__REALTIME_TIMESTAMP']) / 1e6, tz=dt_timezone.utc)
        except (KeyError, TypeError, ValueError):
            at = None
        if is_error(msg, prio):
            key = (unit, group_key(msg))
            g = groups.get(key)
            if g is None:
                g = groups[key] = {'unit': unit, 'key': key[1], 'count': 0, 'first': at, 'last': at, 'priority': prio, 'hours': {}}
            g['count'] += 1
            g['last'] = at or g['last']
            g['priority'] = min(x for x in (g['priority'], prio, 7) if x is not None)
            g['sample'] = mask(msg[:2000])
            g['context'] = [mask(c[:400]) for c in ctx]
            per_unit[unit] = per_unit.get(unit, 0) + 1
            if at:
                hour = at.replace(minute=0, second=0, microsecond=0)
                g['hours'][hour] = g['hours'].get(hour, 0) + 1
                hourly[hour] = hourly.get(hour, 0) + 1
        ctx.append(msg)
    return groups, per_unit, hourly


def report(hours=24, unit=None):
    from .services import discover, units_state
    hours = max(1, min(int(hours), 24 * 7))
    key = f'server:errors:{hours}:{unit}'
    hit = cache.get(key)
    if hit is not None:
        return hit
    names = discover()
    units = [unit] if unit in names else names
    if not probe.has_systemd():
        return {'available': False, 'hours': hours, 'groups': [], 'units': [], 'series': [], 'scanned': 0, 'total': 0}
    lines = read_journal(units, hours) if units else []  # no units: never read the whole journal
    if lines is None:
        return {'available': False, 'hours': hours, 'groups': [], 'units': [], 'series': [], 'scanned': 0, 'total': 0}
    groups, per_unit, hourly = scan(lines, set(units))
    now = timezone.now()
    start = (now - timedelta(hours=hours)).replace(minute=0, second=0, microsecond=0)
    slots = []
    at = start
    while at <= now:
        slots.append(at)
        at += timedelta(hours=1)
    projects = {}
    try:
        projects = {u['unit']: u['project'] for u in units_state()}
    except Exception:  # project names are a nicety
        pass
    rows = []
    for g in sorted(groups.values(), key=lambda g: (-(g['last'] or start).timestamp(), -g['count'])):
        rows.append({**{k: v for k, v in g.items() if k != 'hours'}, 'project': projects.get(g['unit'], ''),
                     'spark': [g['hours'].get(s, 0) for s in slots][-48:]})
    data = {
        'available': True, 'hours': hours, 'unit': unit if unit in names else None, 'scanned': len(lines),
        'truncated': len(lines) >= MAX_LINES, 'total': sum(per_unit.values()),
        'units': sorted(({'unit': u, 'count': n, 'project': projects.get(u, '')} for u, n in per_unit.items()),
                        key=lambda r: -r['count']),
        'all_units': names,
        'series': [{'at': s, 'count': hourly.get(s, 0)} for s in slots],
        'groups': rows[:150],
    }
    cache.set(key, data, 60)
    return data
