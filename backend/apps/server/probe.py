"""Cheap readers for the host: /proc, cgroup v2 files and `systemctl show`. No daemon, no psutil.

Everything here is a plain read of kernel files (microseconds) or one `systemctl` call, so the Server health page
costs nothing while nobody looks at it. CPU percentages need two readings; `cpu_window()` takes them a fraction of a
second apart inside one request rather than keeping state between requests.

Paths are module attributes so tests can point them at a fake tree."""
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

PROC = Path('/proc')
CGROUP = Path('/sys/fs/cgroup')
TICK = os.sysconf('SC_CLK_TCK') if hasattr(os, 'sysconf') else 100
PAGE = os.sysconf('SC_PAGE_SIZE') if hasattr(os, 'sysconf') else 4096
# long unbroken runs (no "/" or "."), as signed tokens, keys and hashes are, are never shown; paths stay readable
SECRETISH = re.compile(r'[A-Za-z0-9_\-+=:]{32,}')


def available():
    """Linux with /proc: the page works. systemd: services can be listed and controlled."""
    return (PROC / 'meminfo').exists()


def has_systemd():
    return Path('/run/systemd/system').is_dir() and bool(shutil.which('systemctl'))


def read(path, default=''):
    try:
        return Path(path).read_text()
    except OSError:
        return default


# ---------------------------------------------------------------- host

def meminfo():
    """Bytes: total, available, used (= total - available), swap total/used."""
    rows = {}
    for line in read(PROC / 'meminfo').splitlines():
        key, _, rest = line.partition(':')
        parts = rest.split()
        if parts:
            rows[key] = int(parts[0]) * 1024
    total, avail = rows.get('MemTotal', 0), rows.get('MemAvailable', 0)
    swap_total, swap_free = rows.get('SwapTotal', 0), rows.get('SwapFree', 0)
    return {'total': total, 'available': avail, 'used': max(0, total - avail),
            'cached': rows.get('Cached', 0) + rows.get('Buffers', 0),
            'swap_total': swap_total, 'swap_used': max(0, swap_total - swap_free)}


def cpu_times():
    """(busy, total) jiffies across all CPUs."""
    first = read(PROC / 'stat').splitlines()[:1]
    if not first:
        return 0, 0
    nums = [int(x) for x in first[0].split()[1:]]
    idle = nums[3] + (nums[4] if len(nums) > 4 else 0)  # idle + iowait
    total = sum(nums[:8])  # guest time is already inside user
    return total - idle, total


def loadavg():
    parts = read(PROC / 'loadavg').split()
    return [float(x) for x in parts[:3]] if len(parts) >= 3 else [0.0, 0.0, 0.0]


def uptime():
    parts = read(PROC / 'uptime').split()
    return float(parts[0]) if parts else 0.0


def cpu_count():
    return os.cpu_count() or 1


def pressure(kind, path=None):
    """Pressure stall info: % of the last 10 s / 60 s that some task (or every task: "full") was stalled on
    memory, CPU or IO. The honest measure of "the server feels hung"."""
    text = read(Path(path) if path else PROC / 'pressure' / kind)
    out = {}
    for line in text.splitlines():
        scope, *fields = line.split()
        vals = dict(f.split('=') for f in fields if '=' in f)
        out[scope] = {'avg10': float(vals.get('avg10', 0)), 'avg60': float(vals.get('avg60', 0)),
                      'avg300': float(vals.get('avg300', 0))}
    return out


def disks():
    """Real filesystems (one row per device), bytes."""
    seen, rows = set(), []
    for line in read(PROC / 'mounts').splitlines():
        dev, mount, fstype, *_ = line.split() + ['', '', '']
        if not dev.startswith('/dev/') or dev in seen or fstype in ('squashfs', 'tmpfs', 'overlay') or '/snap/' in mount:
            continue
        try:
            st = os.statvfs(mount)
        except OSError:
            continue
        seen.add(dev)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        rows.append({'mount': mount, 'device': dev, 'total': total, 'used': total - st.f_bfree * st.f_frsize, 'free': free})
    return rows


# ---------------------------------------------------------------- cgroups

def cgroup_dir(control_group):
    return CGROUP / control_group.lstrip('/') if control_group else None


def cgroup_usage(control_group):
    """Working-set memory (what the kernel can't simply drop: current minus inactive page cache), cumulative CPU
    microseconds, task count, and OOM kills. None when the cgroup is gone."""
    d = cgroup_dir(control_group)
    if not d or not d.is_dir():
        return None
    current = int(read(d / 'memory.current', '0').strip() or 0)
    stat = dict(line.split() for line in read(d / 'memory.stat').splitlines() if line.count(' ') == 1)
    inactive = int(stat.get('inactive_file', 0))
    cpu = dict(line.split() for line in read(d / 'cpu.stat').splitlines() if line.count(' ') == 1)
    events = dict(line.split() for line in read(d / 'memory.events').splitlines() if line.count(' ') == 1)
    limit = read(d / 'memory.max', 'max').strip()
    return {'memory': max(0, current - inactive), 'cpu_usec': int(cpu.get('usage_usec', 0)),
            'tasks': int(read(d / 'pids.current', '0').strip() or 0), 'oom_kills': int(events.get('oom_kill', 0)),
            'limit': int(limit) if limit.isdigit() else None}


def cgroup_of(pid):
    """The cgroup v2 path of a process ("/system.slice/nginx.service"), or ''."""
    for line in read(PROC / str(pid) / 'cgroup').splitlines():
        if line.startswith('0::'):
            return line[3:]
    return ''


def kill_cgroup(control_group):
    """Kill every process in a cgroup at once (kernel >= 5.14). False if not possible."""
    d = cgroup_dir(control_group)
    if not d or not (d / 'cgroup.kill').exists():
        return False
    try:
        (d / 'cgroup.kill').write_text('1')
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- processes

def processes():
    """{pid: (ppid, cpu ticks, rss bytes, comm)} for every process."""
    out = {}
    for entry in PROC.iterdir() if PROC.is_dir() else ():
        if not entry.name.isdigit():
            continue
        raw = read(entry / 'stat')
        if not raw:
            continue
        # comm may contain spaces/parens: split around the last ')'
        head, _, rest = raw.rpartition(')')
        comm = head.partition('(')[2]
        fields = rest.split()
        if len(fields) < 22:
            continue
        out[int(entry.name)] = (int(fields[1]), int(fields[11]) + int(fields[12]), int(fields[21]) * PAGE, comm)
    return out


def cmdline(pid, limit=160):
    """The command line, with tokens and long hashes masked, shortened."""
    raw = read(PROC / str(pid) / 'cmdline').replace('\x00', ' ').strip()
    return SECRETISH.sub('…', raw)[:limit]


def started_seconds_ago(pid):
    raw = read(PROC / str(pid) / 'stat')
    fields = raw.rpartition(')')[2].split()
    if len(fields) < 20:
        return None
    return max(0.0, uptime() - int(fields[19]) / TICK)


def descendants(root, table):
    """root and every process below it."""
    children = {}
    for pid, (ppid, *_rest) in table.items():
        children.setdefault(ppid, []).append(pid)
    out, stack = [], [root]
    while stack:
        pid = stack.pop()
        if pid in table:
            out.append(pid)
            stack.extend(children.get(pid, ()))
    return out


# ---------------------------------------------------------------- a CPU window

def cpu_window(seconds=0.4, cgroups=()):
    """Two readings `seconds` apart: host CPU %, per-cgroup CPU % (of one core = 100) and per-process CPU %.
    Returns (host_pct, {cgroup: pct}, {pid: pct}, process table of the second reading)."""
    b1, t1 = cpu_times()
    g1 = {cg: (cgroup_usage(cg) or {}).get('cpu_usec', 0) for cg in cgroups}
    p1 = processes()
    w1 = time.monotonic()
    time.sleep(seconds)
    b2, t2 = cpu_times()
    p2 = processes()
    wall = max(time.monotonic() - w1, 1e-3)
    g2 = {cg: (cgroup_usage(cg) or {}).get('cpu_usec', 0) for cg in cgroups}
    host = 100.0 * (b2 - b1) / (t2 - t1) if t2 > t1 else 0.0
    groups = {cg: max(0.0, (g2[cg] - g1[cg]) / 1e6 / wall * 100) for cg in cgroups}
    procs = {pid: max(0.0, (p2[pid][1] - p1[pid][1]) / TICK / wall * 100) for pid in p2 if pid in p1}
    return round(host, 1), groups, procs, p2


# ---------------------------------------------------------------- systemd

PROPS = ('Id', 'Description', 'LoadState', 'ActiveState', 'SubState', 'UnitFileState', 'MainPID', 'ControlGroup',
         'NRestarts', 'ActiveEnterTimestamp', 'InactiveEnterTimestamp', 'FragmentPath', 'WorkingDirectory', 'CanReload',
         'Result')


def systemctl(*args, timeout=20):
    """Run systemctl; (ok, output)."""
    try:
        # Django sets TZ to the site's zone; timestamps are parsed as UTC
        p = subprocess.run(['systemctl', *args], capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, 'TZ': 'UTC', 'LC_ALL': 'C.UTF-8'})
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def list_units(patterns=()):
    """Every service unit systemd knows (loaded or with a unit file), filtered by glob patterns if given."""
    ok, out = systemctl('list-units', '--type=service', '--all', '--no-legend', '--plain', '--no-pager', *patterns)
    names = {line.split()[0] for line in out.splitlines() if line.strip()} if ok else set()
    ok, out = systemctl('list-unit-files', '--type=service', '--no-legend', '--no-pager', *patterns)
    if ok:
        names |= {line.split()[0] for line in out.splitlines() if line.strip() and '@.' not in line.split()[0]}
    return sorted(n for n in names if n.endswith('.service'))


def show(units):
    """`systemctl show` for many units in one call: [{prop: value}] in the same order."""
    if not units:
        return []
    ok, out = systemctl('show', '--no-pager', '-p', ','.join(PROPS), '--', *units)
    rows, cur = [], {}
    for line in out.splitlines() + ['']:
        if not line.strip():
            if cur:
                rows.append(cur)
                cur = {}
            continue
        key, _, value = line.partition('=')
        cur[key] = value
    return rows
