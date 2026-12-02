"""Where Claude's processes live, and how much of the server they may take.

Before this, `ai_run` / `ai_deploy` were detached from gunicorn but stayed inside thimitech-portfolio.service's
cgroup: restarting the site killed every running session (and a deploy that restarts the site killed itself), and
nothing stopped a session's builds from eating the memory postgres and the other sites need (the box has no swap).

Now each one runs in its own transient systemd scope:
- sessions and chats in AI_SLICE (`thimiai.slice`), which carries a total memory cap and a low CPU/IO weight, and each
  scope has its own memory cap, so one runaway session is stopped by the kernel instead of hanging the box;
- deploys in AI_OPS_SLICE without caps (builds need room), only so restarting the site never kills them.
New sessions wait in the queue while the server is short of memory (`memory_ok`).

Off on machines without systemd or root (dev, CI): processes are started plainly, as before."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from django.conf import settings

from apps.server import probe

MB = 1024 * 1024


def enabled():
    mode = settings.AI_ISOLATION
    if mode == 'off' or settings.AI_RUN_INLINE:
        return False
    if mode == 'on':
        return True
    return probe.has_systemd() and bool(shutil.which('systemd-run')) and hasattr(os, 'geteuid') and os.geteuid() == 0


def slice_cgroup(name=None):
    return '/' + (name or settings.AI_SLICE)


def apply_limits(s=None):
    """(Re)apply the slice caps. Runtime drop-ins vanish on reboot, so this runs before every launch (~10 ms)."""
    from .models import AISettings
    s = s or AISettings.load()
    if not enabled():
        return False
    mem = s.memory_max_mb
    # MemoryMax only. MemoryHigh would throttle instead of stopping, and with no swap a session over it crawls
    # for minutes ("hangs") rather than being stopped. At the cap the kernel drops the scope's page cache first,
    # then kills its largest process.
    ok, _ = probe.systemctl('set-property', '--runtime', settings.AI_SLICE, f'MemoryMax={mem}M', 'MemoryHigh=infinity',
                            'MemorySwapMax=0', f'CPUWeight={s.cpu_weight}', f'IOWeight={s.cpu_weight}')
    return ok


def scoped(cmd, kind, pk, limited=True):
    """Wrap a command so it runs in its own scope (or return it unchanged when isolation is off)."""
    if not enabled():
        return cmd
    from .models import AISettings
    unit = f'thimi{kind}-{pk}-{int(time.time())}'
    if limited:
        s = AISettings.load()
        apply_limits(s)
        props = ['-p', f'MemoryMax={s.run_memory_max_mb}M', '-p', 'MemorySwapMax=0', '-p', 'TasksMax=2048',
                 f'--slice={settings.AI_SLICE}']
    else:
        props = [f'--slice={settings.AI_OPS_SLICE}']
    return ['systemd-run', '--scope', '--quiet', '--collect', f'--unit={unit}', *props, '--', *cmd]


def detach(kind, pk, command, log, limited=True):
    """Start `manage.py <command> ...` fully detached (double fork via sh: it outlives the request and is never a
    zombie of the web worker), in its own scope."""
    cmd = scoped([sys.executable, str(Path(settings.BASE_DIR) / 'manage.py'), *command], kind, pk, limited=limited)
    subprocess.run(['/bin/sh', '-c', 'log="$1"; shift; nohup "$@" >>"$log" 2>&1 </dev/null &', 'sh', str(log), *cmd],
                   cwd=settings.BASE_DIR, check=False, timeout=10,
                   env={k: v for k, v in os.environ.items() if not k.startswith('ANTHROPIC_')})


# ---------------------------------------------------------------- admission

DEFERRED_KEY = 'ai:deferred_at'


def note_deferred():
    """Remember that something waited for memory (cache, not the DB: a refused request rolls its writes back)."""
    from django.core.cache import cache
    from django.utils import timezone
    cache.set(DEFERRED_KEY, timezone.now().isoformat(), 86400)


def deferred_at():
    from django.core.cache import cache
    return cache.get(DEFERRED_KEY)


def memory_ok(s=None):
    """Enough free memory to start another session or chat."""
    from .models import AISettings
    s = s or AISettings.load()
    if not probe.available():
        return True
    return probe.meminfo()['available'] >= s.min_free_mb * MB


# ---------------------------------------------------------------- usage

def in_slice(cgroup):
    return bool(cgroup) and cgroup.startswith(slice_cgroup() + '/')


def usage(pid, table=None):
    """Memory, CPU microseconds and task count for a session's runner process and everything under it. Sessions
    started before isolation (or with it off) are measured by walking their process tree."""
    if not pid or not probe.available():
        return None
    cg = probe.cgroup_of(pid)
    if in_slice(cg):
        u = probe.cgroup_usage(cg)
        if u:
            return {**u, 'cgroup': cg, 'isolated': True}
    table = table if table is not None else probe.processes()
    if pid not in table:
        return None
    pids = probe.descendants(pid, table)
    return {'memory': sum(table[p][2] for p in pids), 'cpu_usec': int(sum(table[p][1] for p in pids) / probe.TICK * 1e6),
            'tasks': len(pids),
            'oom_kills': 0, 'limit': None, 'cgroup': cg, 'isolated': False}


def oom_killed():
    """Called inside a runner: did the kernel kill something in this scope for going over its memory cap?"""
    cg = probe.cgroup_of(os.getpid())
    u = probe.cgroup_usage(cg) if in_slice(cg) else None
    return (u or {}).get('oom_kills', 0) > 0, (u or {}).get('limit')


def kill(pid):
    """Stop a session hard: the whole scope at once, else the process tree from the bottom up."""
    if not pid:
        return False
    cg = probe.cgroup_of(pid)
    if in_slice(cg) and probe.kill_cgroup(cg):
        return True
    table = probe.processes()
    if pid not in table:
        return False
    for p in reversed(probe.descendants(pid, table)):
        try:
            os.kill(p, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    return True
