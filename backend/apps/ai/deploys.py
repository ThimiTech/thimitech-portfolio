"""Ship, deploy and restart AI-enabled projects from the workspace, through the server-projects skill's `proj` CLI.

`proj` does the real work and keeps its safety rules: one operation at a time per repo (lock), a database backup when
migrations changed, the project's own deploy script, a health check, and an entry in the shared journal. This module
only decides who may start what, launches `manage.py ai_deploy <id>` detached (it outlives the request and gunicorn
restarts), streams the output into DeployRun.output for the page to poll, and closes the ticket after a ship."""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import DeployRun, ProjectAgent

BRANCH = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$')
CLAUDE_BRANCH = re.compile(r'^claude/(?P<key>[a-z0-9_-]+)-(?P<id>\d+)$')
MAX_OUTPUT = 200_000
STRIP_ENV = ('ANTHROPIC_', 'CLAUDECODE', 'CLAUDE_CODE_')


def proj_bin():
    return settings.AI_PROJ_BIN or shutil.which('proj') or '/usr/local/bin/proj'


def env(user=None):
    """`proj` runs in another project's checkout: none of the platform's secrets or Django settings go with it."""
    from .runner import PLATFORM_PROCESS, PLATFORM_SECRETS
    out = {k: v for k, v in os.environ.items() if not k.startswith(STRIP_ENV + PLATFORM_SECRETS + PLATFORM_PROCESS)}
    out['PATH'] = os.pathsep.join(p for p in (settings.AI_EXTRA_PATH, '/usr/local/bin', out.get('PATH', '/usr/bin:/bin')) if p)
    out['PROJ_ACTOR'] = f'{user.full_name or user.email} (workspace)' if user else 'workspace'
    return out


def _git(repo, *args):
    p = subprocess.run(['git', '-C', repo, *args], capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout.strip()


def repo_of(project):
    cfg = ProjectAgent.objects.filter(project=project).first()
    if not cfg or not cfg.repo_path or not Path(cfg.repo_path).is_dir():
        raise ValidationError('This project has no server checkout set up (Claude settings → project path).')
    return cfg.repo_path


def registered(repo):
    """Is the checkout one of the server-projects skill's projects? (`proj info` resolves it from the directory.)"""
    try:
        p = subprocess.run([proj_bin(), 'info'], cwd=repo, capture_output=True, text=True, timeout=30, env=env())
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0


def main_branch(repo):
    return _git(repo, 'symbolic-ref', '--short', 'HEAD')[1] or 'main'


def task_of(project, branch):
    from apps.pm.models import Task
    m = CLAUDE_BRANCH.match(branch)
    if not m or m['key'] != project.key.lower():
        return None
    return Task.objects.filter(pk=m['id'], column__board__project=project).select_related('column').first()


def ready_branches(project, repo):
    """Local branches with commits the live checkout doesn't have yet: what can be shipped."""
    main = main_branch(repo)
    code, out = _git(repo, 'for-each-ref', '--sort=-committerdate', '--format=%(refname:short)', 'refs/heads/')
    rows = []
    for branch in out.splitlines()[:50] if code == 0 else []:
        if branch == main:
            continue
        ahead = _git(repo, 'rev-list', '--count', f'{main}..{branch}')[1]
        if not ahead.isdigit() or int(ahead) == 0:
            continue
        behind = _git(repo, 'rev-list', '--count', f'{branch}..{main}')[1]
        last = _git(repo, 'log', '-1', '--format=%h%x09%s%x09%cI', branch)[1].split('\t')
        task = task_of(project, branch)
        rows.append({'branch': branch, 'ahead': int(ahead), 'behind': int(behind) if behind.isdigit() else 0,
                     'commit': last[0], 'subject': last[1] if len(last) > 1 else '', 'date': last[2] if len(last) > 2 else None,
                     'task': task.pk if task else None, 'task_key': f'{project.key}-{task.pk}' if task else None,
                     'task_title': task.title if task else None, 'task_status': task.column.status if task else None})
    return rows


def status_text(repo):
    try:
        p = subprocess.run([proj_bin(), 'status', '-n', '12'], cwd=repo, capture_output=True, text=True, timeout=60, env=env())
    except (OSError, subprocess.SubprocessError) as e:
        return f'Could not run proj status: {e}'
    return (p.stdout or p.stderr).strip()


def ship_info(task):
    """For the issue panel and session page: is there a branch for this ticket waiting to ship?"""
    project = task.column.board.project
    try:
        repo = repo_of(project)
    except ValidationError:
        return None
    branch = f'claude/{project.key}-{task.pk}'.lower()
    main = main_branch(repo)
    if _git(repo, 'rev-parse', '--verify', '--quiet', f'refs/heads/{branch}')[0]:
        return None
    ahead = _git(repo, 'rev-list', '--count', f'{main}..{branch}')[1]
    active = DeployRun.objects.filter(project=project, status__in=DeployRun.ACTIVE).first()
    last = DeployRun.objects.filter(task=task, kind='ship').first()
    return {'branch': branch, 'ahead': int(ahead) if ahead.isdigit() else 0, 'project': project.pk,
            'busy': active.pk if active else None, 'last': {'id': last.pk, 'status': last.status} if last else None}


# ---------------------------------------------------------------- starting

def start(project, user, kind, branch=''):
    repo = repo_of(project)
    if not registered(repo):
        raise ValidationError('This checkout is not registered with the server-projects skill (proj); a super admin adds '
                              'its manifest first.')
    task = None
    if kind == DeployRun.Kind.SHIP:
        branch = (branch or '').strip()
        if not BRANCH.match(branch) or '..' in branch:
            raise ValidationError({'branch': 'Not a valid branch name.'})
        if branch == main_branch(repo):
            raise ValidationError({'branch': 'That is the live branch; use Deploy instead.'})
        if _git(repo, 'rev-parse', '--verify', '--quiet', f'refs/heads/{branch}')[0]:
            raise ValidationError({'branch': 'No such branch on the server.'})
        task = task_of(project, branch)
    else:
        branch = ''
    try:
        with transaction.atomic():
            run = DeployRun.objects.create(project=project, task=task, kind=kind, branch=branch, started_by=user)
    except IntegrityError:
        raise ValidationError('Another deploy is already running on this project. Wait for it to finish.')
    transaction.on_commit(lambda: launch(run.pk))
    return run


def launch(pk):
    """Detached, in its own (uncapped) scope: a deploy that restarts the site must not be killed by that restart."""
    if settings.AI_RUN_INLINE:
        execute(pk)
        return
    from .isolation import detach
    from .runner import runtime_dir
    detach('deploy', pk, ['ai_deploy', str(pk)], runtime_dir('logs') / f'deploy-{pk}.log', limited=False)


# ---------------------------------------------------------------- running (in the detached process)

def command(run):
    by = run.started_by.full_name if run.started_by else 'workspace'
    note = f'{run.project.key}-{run.task_id} ' if run.task_id else ''
    if run.kind == DeployRun.Kind.SHIP:
        return [proj_bin(), 'ship', '.', run.branch, '--note', f'{note}shipped from the workspace by {by}']
    if run.kind == DeployRun.Kind.DEPLOY:
        return [proj_bin(), 'deploy', '.', '--note', f'deployed from the workspace by {by}']
    return [proj_bin(), 'restart', '.', '--note', f'restarted from the workspace by {by}']


def execute(pk):
    run = DeployRun.objects.select_related('project', 'started_by', 'task').get(pk=pk)
    if not DeployRun.objects.filter(pk=pk, status=DeployRun.Status.QUEUED).update(status=DeployRun.Status.RUNNING, pid=os.getpid()):
        return
    output, code = [], None
    try:
        repo = repo_of(run.project)
        proc = subprocess.Popen(command(run), cwd=repo, env=env(run.started_by), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        flushed = time.monotonic()
        for line in proc.stdout:
            output.append(line)
            if time.monotonic() - flushed > 1:
                DeployRun.objects.filter(pk=pk).update(output=''.join(output)[-MAX_OUTPUT:])
                flushed = time.monotonic()
        code = proc.wait()
        commit = _git(repo, 'rev-parse', '--short', 'HEAD')[1]
    except Exception as e:  # record it: a deploy must never be left "running"
        output.append(f'\n{type(e).__name__}: {e}\n')
        commit = ''
    ok = code == 0
    DeployRun.objects.filter(pk=pk).update(status=DeployRun.Status.SUCCEEDED if ok else DeployRun.Status.FAILED,
                                           output=''.join(output)[-MAX_OUTPUT:], commit=commit, pid=None, ended_at=timezone.now())
    if ok and run.kind == DeployRun.Kind.SHIP and run.task_id:
        close_ticket(run, commit)


@transaction.atomic
def close_ticket(run, commit):
    """A shipped ticket is done: comment who shipped what, and move it to the board's Done column."""
    from apps.pm import activity
    from apps.pm.models import Comment, Task
    task = Task.objects.select_for_update().select_related('column__board').get(pk=run.task_id)
    by = run.started_by
    if by:
        Comment.objects.create(task=task, author=by, body=f'🚀 Shipped to production from the workspace: `{run.branch}` '
                                                          f'merged and deployed (live commit `{commit}`). Log: /app/ai/server/{run.project_id}?deploy={run.pk}')
    done = task.column.board.columns.filter(status='done').order_by('position', 'id').first()
    if done and task.column_id != done.pk:
        before = activity.snapshot(task)
        task.column = done
        task.save(update_fields=['column', 'updated_at'])
        activity.record(task, before, by)


def reap():
    """Operations whose process vanished (server reboot) are marked failed, never left running."""
    from .runner import alive
    for run in DeployRun.objects.filter(status=DeployRun.Status.RUNNING):
        if not alive(run.pid) and run.updated_at < timezone.now() - timezone.timedelta(seconds=60):
            DeployRun.objects.filter(pk=run.pk).update(status=DeployRun.Status.FAILED, ended_at=timezone.now(),
                                                       output=run.output + '\n[the deploy process ended unexpectedly]')

