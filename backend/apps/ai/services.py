"""Starting sessions, the hooks pm calls, and the subscription status."""
import json
import subprocess
import time
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .access import agent_user, can_use_project, is_agent
from .models import AgentEvent, AgentRun, AISettings, ProjectAgent
from . import runner

_status_cache = {'at': 0.0, 'value': None}


def config_for(project):
    return ProjectAgent.objects.filter(project=project).first()


def ready(project):
    cfg = config_for(project)
    return cfg if cfg and cfg.enabled and cfg.repo_path else None


def validate_repo_path(path):
    path = (path or '').strip()
    if not path:
        return ''
    p = Path(path)
    if not p.is_absolute():
        raise ValidationError({'repo_path': 'Use an absolute path on the server.'})
    p = p.resolve()
    if not p.is_dir():
        raise ValidationError({'repo_path': 'No such directory on the server.'})
    roots = [Path(r).resolve() for r in settings.AI_PROJECT_ROOTS]
    if roots and not any(p == r or r in p.parents for r in roots):
        raise ValidationError({'repo_path': f'Projects must live under: {", ".join(map(str, roots))}.'})
    return str(p)


def enable(project, cfg):
    """An enabled project has the Claude account as a member, so issues can be assigned to it."""
    if cfg.enabled:
        project.members.add(agent_user())


def start_run(project, user, task=None, prompt=''):
    """Queue a session (a ticket, or a free-form prompt) and start it when a slot is free."""
    if not ready(project):
        raise ValidationError('Claude is not set up for this project yet.')
    if task is None and not prompt.strip():
        raise ValidationError({'prompt': 'Say what Claude should do.'})
    title = task.title if task else prompt.strip().splitlines()[0][:200]
    try:
        with transaction.atomic():
            run = AgentRun.objects.create(project=project, task=task, triggered_by=user, prompt=prompt.strip(), title=title)
            AgentEvent.objects.create(run=run, kind=AgentEvent.Kind.STATUS, author=user,
                                      text=f'Started by {user.full_name}' if user else 'Started')
    except IntegrityError:
        raise ValidationError('Claude is already working on this issue.')
    transaction.on_commit(runner.start_queued)
    return run


def send_message(run, user, text):
    """A person writes to the session: delivered live while it runs, or it resumes the session."""
    text = (text or '').strip()
    if not text:
        raise ValidationError({'text': 'Write a message.'})
    if run.status == AgentRun.Status.QUEUED and not run.started:
        raise ValidationError('The session has not started yet.')
    AgentEvent.objects.create(run=run, kind=AgentEvent.Kind.MESSAGE, text=text[:20000], author=user, delivered=False)
    if run.status not in AgentRun.ACTIVE:
        if not ready(run.project):
            raise ValidationError('Claude is turned off for this project.')
        AgentRun.objects.filter(pk=run.pk).exclude(status__in=AgentRun.ACTIVE).update(
            status=AgentRun.Status.QUEUED, error='', stop_requested=False)
        transaction.on_commit(runner.start_queued)


def stop(run):
    if run.status == AgentRun.Status.QUEUED:
        AgentRun.objects.filter(pk=run.pk).update(status=AgentRun.Status.STOPPED, ended_at=timezone.now())
        AgentEvent.objects.create(run=run, kind=AgentEvent.Kind.STATUS, text='Stopped before it started.')
    elif run.status == AgentRun.Status.RUNNING:
        AgentRun.objects.filter(pk=run.pk).update(stop_requested=True)
    elif run.status == AgentRun.Status.WAITING:
        AgentRun.objects.filter(pk=run.pk).update(status=AgentRun.Status.STOPPED, ended_at=timezone.now(), question='')
        AgentEvent.objects.create(run=run, kind=AgentEvent.Kind.STATUS, text='Closed while waiting for an answer.')


# ---------------------------------------------------------------- hooks called from pm views

def on_task_saved(task, previous_assignee_id, actor):
    """Assigning an issue to Claude on an AI project (auto-start on) starts a session, if the person may."""
    if not task.assignee_id or task.assignee_id == previous_assignee_id or not is_agent(task.assignee):
        return
    project = task.column.board.project
    cfg = ready(project)
    if not cfg or not cfg.auto_start or task.type in task.CONTAINERS or not can_use_project(actor, project):
        return
    if task.ai_runs.filter(status__in=AgentRun.ACTIVE).exists():
        return
    start_run(project, actor, task=task)


def on_comment(comment):
    """A reply on a ticket whose session is waiting for an answer resumes it."""
    if is_agent(comment.author):
        return
    run = comment.task.ai_runs.filter(status=AgentRun.Status.WAITING).order_by('-id').first()
    if run is not None:
        send_message(run, comment.author, comment.body)


# ---------------------------------------------------------------- subscription status

def cli_status(force=False):
    """`claude auth status` + version, cached for a minute. Says whether the login is a subscription."""
    if not force and _status_cache['value'] and time.monotonic() - _status_cache['at'] < 60:
        return _status_cache['value']
    value = {'installed': False, 'version': '', 'logged_in': False, 'auth_method': '', 'subscription': '', 'email': '',
             'org': '', 'login_expires_at': None, 'error': ''}
    try:
        env = runner.claude_env()
        ver = subprocess.run([runner.claude_bin(), '--version'], capture_output=True, text=True, timeout=20, env=env)
        value['installed'] = ver.returncode == 0
        value['version'] = ver.stdout.strip()
        out = subprocess.run([runner.claude_bin(), 'auth', 'status'], capture_output=True, text=True, timeout=20, env=env)
        data = json.loads(out.stdout or '{}')
        value.update(logged_in=bool(data.get('loggedIn')), auth_method=data.get('authMethod', ''),
                     subscription=data.get('subscriptionType') or data.get('planTier') or '',
                     email=data.get('email', ''), org=data.get('orgName', ''), login_expires_at=data.get('loginExpiresAt'))
    except FileNotFoundError:
        value['error'] = 'The claude CLI is not installed on the server.'
    except (subprocess.TimeoutExpired, ValueError) as e:
        value['error'] = f'Could not read the login status ({type(e).__name__}).'
    value['uses_subscription'] = value['logged_in'] and value['auth_method'] in ('claude.ai', 'oauth_token', 'oauthToken')
    _status_cache.update(at=time.monotonic(), value=value)
    return value


def overview(runs):
    """The Claude page header; `runs` is what this person may see, so counts never reveal other projects."""
    runner.reap()
    s = AISettings.load()
    bot = agent_user()
    today = timezone.localdate()
    return {
        'agent': {'id': bot.pk, 'name': bot.full_name, 'email': bot.email, 'clearance': bot.clearance,
                  'projects': list(bot.work_projects.values('id', 'name', 'key'))},
        'cli': cli_status(),
        'usage': s.rate_limit, 'usage_at': s.rate_limit_at,
        'models': {'chat': s.chat_model, 'agent': s.agent_model, 'max_parallel_runs': s.max_parallel_runs},
        'counts': {'running': runs.filter(status='running').count(), 'queued': runs.filter(status='queued').count(),
                   'waiting': runs.filter(status='waiting').count(),
                   'today': runs.filter(created_at__date=today).count(),
                   'completed': runs.filter(status='completed').count(), 'failed': runs.filter(status='failed').count()},
    }


def chat_capacity():
    """Why a new chat turn can't start now ('' = it can): too many answering at once, or the server short of memory."""
    from . import isolation
    from .models import ChatConversation
    s = AISettings.load()
    if ChatConversation.objects.filter(status='running').count() >= s.max_parallel_chats:
        return 'Claude is answering several people right now. Try again in a minute.'
    if not isolation.memory_ok(s):
        isolation.note_deferred()
        return 'The server is short of memory right now, so Claude is paused. Try again in a few minutes.'
    return ''
