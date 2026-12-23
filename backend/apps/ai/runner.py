"""Runs the `claude` CLI headless on the server's subscription login and records what it does.

`launch()` starts `manage.py ai_run <kind> <id>` detached (it outlives the web request and gunicorn restarts);
that process calls `run_chat` or `run_agent`, which spawn `claude -p --output-format stream-json`, feed it
stream-json input and turn its output into ChatMessage / AgentEvent rows the UI polls.

Never an API key: ANTHROPIC_* variables are stripped from the CLI's environment, so it can only use the
claude.ai login (`claude auth login`, or CLAUDE_CODE_OAUTH_TOKEN from `claude setup-token`)."""
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections, transaction
from django.db.models import F
from django.utils import timezone

from .models import AgentEvent, AgentRun, AISettings, ChatConversation, ChatMessage, ProjectAgent
from .mcp import AGENT_TOOLS, CHAT_TOOLS, make_token
from . import isolation, prompts, workspace

# The platform's own secrets. The `claude` process (and every command it runs) never gets them: an agent working on
# this very repo would otherwise reach the production database with them. The MCP server keeps them (it is the
# platform, acting as the person), through its 0600 config file.
PLATFORM_SECRETS = ('SECRET_KEY', 'DB_', 'DATABASE_URL', 'CELERY_BROKER_URL', 'REDIS_URL', 'ZOHO_', 'MAIL_TOKEN_KEY',
                    'EMAIL_HOST_', 'AWS_', 'SENTRY_DSN')
# The platform's own process settings. Inherited, they point every other Django project's commands at ours
# (manage.py only `setdefault`s DJANGO_SETTINGS_MODULE, so `config.settings` wins and imports fail).
PLATFORM_PROCESS = ('DJANGO_SETTINGS_MODULE', 'DJANGO_CONFIGURATION', 'PYTHONPATH', 'VIRTUAL_ENV')
STRIP_ENV = ('ANTHROPIC_', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_SESSION', 'CLAUDE_CODE_CHILD',
             'CLAUDE_CODE_MESSAGING', 'CLAUDE_CODE_SSE', 'CLAUDE_CODE_EXECPATH', 'CLAUDE_CODE_USE_', 'CLAUDE_PID', 'AI_AGENT')
DEFAULT_AGENT_TOOLS = ['Read', 'Edit', 'Write', 'Glob', 'Grep', 'TodoWrite', 'Bash(git *)',
                       'Bash(ls*)', 'Bash(cat*)', 'Bash(head*)', 'Bash(tail*)', 'Bash(wc*)', 'Bash(find*)', 'Bash(grep*)',
                       'Bash(echo*)', 'Bash(printf*)', 'Bash(pwd)', 'Bash(mkdir*)', 'Bash(touch*)', 'Bash(diff*)',
                       'Bash(sort*)', 'Bash(which*)',
                       'Bash(npm test*)', 'Bash(npm run*)', 'Bash(npx vitest*)', 'Bash(npx tsc*)', 'Bash(pytest*)',
                       'Bash(python -m pytest*)', 'Bash(python manage.py test*)', 'Bash(python manage.py check*)',
                       'Bash(python manage.py makemigrations*)']
# Deny rules beat allow rules. Pushing is denied unless the project's extra rules allow it explicitly.
DENIED_GIT = ['Bash(git push*)', 'Bash(git * push*)', 'Bash(git remote*)', 'Bash(git reset --hard*)', 'Bash(git clean*)',
              'Bash(git filter-branch*)', 'Bash(git * --force*)', 'Bash(git config --global*)']
FLUSH_EVERY = 0.3


def fresh_db():
    """Long-lived runner: drop stale connections between polls (not inline, where the caller owns the connection)."""
    if not settings.AI_RUN_INLINE:
        close_old_connections()


# ---------------------------------------------------------------- environment

def claude_bin():
    return settings.AI_CLAUDE_BIN or shutil.which('claude') or str(Path.home() / '.local/bin/claude')


def runtime_dir(*parts):
    path = Path(settings.AI_RUNTIME_DIR, *parts)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def claude_env(extra=None, secrets=True):
    """The CLI's environment: never an API key; without the platform's secrets unless `secrets` (the MCP server)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(STRIP_ENV) or k == 'CLAUDE_CODE_OAUTH_TOKEN'}
    if not secrets:
        env = {k: v for k, v in env.items() if not k.startswith(PLATFORM_SECRETS + PLATFORM_PROCESS)}
    env.update(extra or {})
    if settings.AI_EXTRA_PATH:
        env['PATH'] = settings.AI_EXTRA_PATH + os.pathsep + env.get('PATH', '/usr/bin:/bin')
    env.setdefault('HOME', str(Path.home()))
    env['CLAUDE_CODE_DISABLE_TERMINAL_TITLE'] = '1'
    return env


def mcp_config(token):
    """A 0600 file (it carries the environment, so the database settings never show in `ps`)."""
    server = {'command': sys.executable, 'args': [str(Path(settings.BASE_DIR) / 'manage.py'), 'ai_mcp', token],
              'env': {k: v for k, v in claude_env().items() if not k.startswith('CLAUDE_')}}
    fd, path = tempfile.mkstemp(prefix='mcp-', suffix='.json', dir=runtime_dir('mcp'))
    with os.fdopen(fd, 'w') as f:
        json.dump({'mcpServers': {'thimi': server}}, f)
    return path


def tool_names(tools):
    return [f'mcp__thimi__{t["name"]}' for t in tools]


def finish_status(run):
    cfg = ProjectAgent.objects.filter(project_id=run.project_id).first()
    return cfg.finish_status if cfg else 'done'


def user_line(text):
    return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': text}}) + '\n'


# ---------------------------------------------------------------- the process

class Session:
    """One `claude -p` process: stdin stays open for stream-json input until `close_input()`."""

    def __init__(self, cmd, cwd, env=None):
        self.proc = subprocess.Popen(cmd, cwd=cwd, env=claude_env(env, secrets=False), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1, start_new_session=True)
        self.lines = queue.Queue()
        self.stderr = []
        threading.Thread(target=self._pump, args=(self.proc.stdout, self.lines), daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()

    @staticmethod
    def _pump(stream, q):
        for line in stream:
            q.put(line)
        q.put(None)

    def _drain(self):
        for line in self.proc.stderr:
            self.stderr.append(line)
            del self.stderr[:-40]

    def send(self, text):
        try:
            self.proc.stdin.write(user_line(text))
            self.proc.stdin.flush()
            return True
        except (BrokenPipeError, ValueError, OSError):
            return False

    def close_input(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass

    def kill(self):
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)

    def messages(self, tick=1.0):
        """Yield parsed stream-json objects; None on each idle tick so callers can poll the database."""
        while True:
            try:
                line = self.lines.get(timeout=tick)
            except queue.Empty:
                yield None
                continue
            if line is None:
                return
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except ValueError:
                continue


def base_cmd(session_id, started, model):
    cmd = [claude_bin(), '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose']
    cmd += ['--resume', str(session_id)] if started else ['--session-id', str(session_id)]
    if model:
        cmd += ['--model', model]
    return cmd


def note_rate_limit(msg):
    info = msg.get('rate_limit_info')
    if isinstance(info, dict):
        AISettings.objects.filter(pk=1).update(rate_limit=info, rate_limit_at=timezone.now())


def blocks(msg):
    content = (msg.get('message') or {}).get('content')
    return content if isinstance(content, list) else []


# ---------------------------------------------------------------- chat

def chat_cmd(conv):
    s = AISettings.load()
    cmd = base_cmd(conv.session_id, conv.started, s.chat_model or 'claude-haiku-5-5')
    cmd += ['--tools', '', '--mcp-config', mcp_config(make_token(mode='chat', user=conv.user_id, conv=conv.pk)),
            '--strict-mcp-config', '--allowedTools', ','.join(tool_names(CHAT_TOOLS)), '--permission-mode', 'dontAsk',
            '--setting-sources', '', '--disable-slash-commands', '--include-partial-messages']
    if not conv.started:
        cmd += ['--system-prompt', prompts.chat_system(conv.user)]
    return cmd


class ChatWriter:
    """Builds the assistant reply as it streams: one text segment per API message, flushed a few times a second."""

    def __init__(self, conv):
        self.conv = conv
        self.reply = ChatMessage.objects.create(conversation=conv, role='assistant', text='')
        self.segments, self.order, self.current = {}, [], None
        self.tools, self.dirty, self.flushed = [], False, 0.0

    def text(self):
        return '\n\n'.join(t for t in (self.segments[k] for k in self.order) if t.strip())

    def on(self, msg):
        kind = msg.get('type')
        if kind == 'stream_event':
            ev = msg.get('event') or {}
            if ev.get('type') == 'message_start':
                self.current = (ev.get('message') or {}).get('id')
                if self.current not in self.segments:
                    self.segments[self.current] = ''
                    self.order.append(self.current)
            elif ev.get('type') == 'content_block_delta' and (ev.get('delta') or {}).get('type') == 'text_delta' and self.current:
                self.segments[self.current] += ev['delta'].get('text', '')
                self.dirty = True
        elif kind == 'assistant':
            mid = (msg.get('message') or {}).get('id')
            texts = [b.get('text', '') for b in blocks(msg) if b.get('type') == 'text']
            for b in blocks(msg):
                if b.get('type') == 'tool_use':
                    self.tools.append(b.get('name', '').removeprefix('mcp__thimi__'))
                    self.dirty = True
            if texts and mid:
                if mid not in self.segments:
                    self.order.append(mid)
                    self.segments[mid] = ''
                # partial deltas and the full block can both arrive; the full block wins
                full = ''.join(texts)
                if len(full) >= len(self.segments[mid]):
                    self.segments[mid] = full
                self.dirty = True
        elif kind == 'rate_limit_event':
            note_rate_limit(msg)
        self.flush()

    def flush(self, force=False):
        if self.dirty and (force or time.monotonic() - self.flushed > FLUSH_EVERY):
            ChatMessage.objects.filter(pk=self.reply.pk).update(text=self.text(), tools=self.tools[-20:])
            ChatConversation.objects.filter(pk=self.conv.pk).update(updated_at=timezone.now())
            self.dirty, self.flushed = False, time.monotonic()


def run_chat(conv_id):
    conv = ChatConversation.objects.select_related('user').get(pk=conv_id)
    prompt = conv.messages.filter(role='user').last()
    if prompt is None:
        ChatConversation.objects.filter(pk=conv.pk).update(status='idle', pid=None)
        return
    ChatConversation.objects.filter(pk=conv.pk).update(pid=os.getpid(), status='running', error='')
    writer, error, cfg = ChatWriter(conv), '', None
    try:
        cmd = chat_cmd(conv)
        cfg = cmd[cmd.index('--mcp-config') + 1]
        session = Session(cmd, runtime_dir('chat'))
        session.send(prompt.text)
        session.close_input()
        last_poll = 0.0
        for msg in session.messages(tick=0.5):
            if msg is None or time.monotonic() - last_poll > 1:
                last_poll = time.monotonic()
                if ChatConversation.objects.filter(pk=conv.pk, stop_requested=True).exists():
                    session.kill()
                    error = 'Stopped.'
                    break
                fresh_db()
            if msg is None:
                continue
            if msg.get('type') == 'system' and msg.get('subtype') == 'init':
                ChatConversation.objects.filter(pk=conv.pk).update(started=True)
            elif msg.get('type') == 'result':
                if msg.get('is_error') and not writer.text():
                    error = str(msg.get('result') or 'Claude could not answer.')[:500]
                continue
            writer.on(msg)
        session.proc.wait()
        if session.proc.returncode not in (0, None) and not writer.text() and not error:
            error = (''.join(session.stderr).strip() or f'claude exited with {session.proc.returncode}')[-500:]
    except FileNotFoundError:
        error = 'The claude CLI is not installed on the server.'
    finally:
        writer.flush(force=True)
        if not writer.reply.text and not writer.text():
            ChatMessage.objects.filter(pk=writer.reply.pk).update(text=f'⚠️ {error}' if error else '…')
        ChatConversation.objects.filter(pk=conv.pk).update(
            status='error' if error and error != 'Stopped.' else 'idle', error=error, pid=None, stop_requested=False)
        if cfg:
            Path(cfg).unlink(missing_ok=True)


# ---------------------------------------------------------------- agent

def agent_cmd(run, cfg):
    s = AISettings.load()
    model = (cfg.model or s.agent_model or '').strip()
    cmd = base_cmd(run.session_id, run.started, model)
    rules = [line.strip() for line in cfg.allowed_tools.splitlines() if line.strip()]
    extra = [r for r in rules if not r.startswith('!')]
    deny = [r[1:].strip() for r in rules if r.startswith('!') and r[1:].strip()]  # "!Bash(npm run deploy*)" denies
    tools = DEFAULT_AGENT_TOOLS + extra + tool_names(AGENT_TOOLS)
    denied = [d for d in DENIED_GIT if 'push' not in d or not any('push' in e for e in extra)] + deny
    cmd += ['--permission-mode', cfg.permission_mode, '--allowedTools', ','.join(tools), '--disallowedTools', ','.join(denied),
            '--permission-prompts', 'none',
            '--mcp-config', mcp_config(make_token(mode='agent', run=run.pk)), '--strict-mcp-config',
            '--setting-sources', 'project,local', '--append-system-prompt', prompts.agent_system(run, cfg)]
    for plugin in settings.AI_PLUGIN_DIRS:  # e.g. the server-projects skill (proj status / check / ship)
        if Path(plugin).is_dir():
            cmd += ['--plugin-dir', plugin]
    return cmd, model


def memory_cap_message():
    killed, limit = isolation.oom_killed()
    if not killed:
        return ''
    cap = f' ({limit // isolation.MB} MB)' if limit else ''
    return (f'The session went over its memory limit{cap}, so the server stopped part of it. Ask Claude to do less at '
            'once (one test file, no full build), or raise the per-session limit in Server health → AI.')


def event(run, kind, text='', **data):
    return AgentEvent.objects.create(run=run, kind=kind, text=text[:20000], data=data)


def tool_summary(block):
    name, args = block.get('name', ''), block.get('input') or {}
    name = name.removeprefix('mcp__thimi__')
    key = next((k for k in ('command', 'file_path', 'pattern', 'path', 'status', 'question', 'title', 'body', 'summary') if k in args), None)
    detail = str(args.get(key, ''))[:300] if key else ''
    return name, detail


def tool_result_text(block):
    content = block.get('content')
    if isinstance(content, list):
        content = '\n'.join(c.get('text', '') for c in content if isinstance(c, dict))
    return str(content or '')


def pending(run):
    return list(run.events.filter(kind=AgentEvent.Kind.MESSAGE, delivered=False).select_related('author'))


def deliver(session, run, rows):
    for row in rows:
        who = row.author.full_name if row.author else 'Someone'
        if session.send(f'[Message from {who} via the workspace]\n{row.text}'):
            AgentEvent.objects.filter(pk=row.pk).update(delivered=True)


def first_prompt(run):
    if run.started:
        return None
    return prompts.agent_task(run) if run.task_id else run.prompt


def run_agent(run_id):
    from . import board
    from .access import agent_user
    run = AgentRun.objects.select_related('project', 'task__column__board__project', 'triggered_by').get(pk=run_id)
    cfg = ProjectAgent.objects.filter(project=run.project).first()
    if cfg is None or not cfg.enabled or not cfg.repo_path or not Path(cfg.repo_path).is_dir():
        fail(run, 'Claude is not enabled for this project, or its server path is missing.')
        return
    claimed = AgentRun.objects.filter(pk=run.pk, status=AgentRun.Status.QUEUED).update(
        status=AgentRun.Status.RUNNING, pid=os.getpid(), started_at=F('started_at') if run.started_at else timezone.now(),
        stop_requested=False, question='', ended_at=None, cwd=cfg.repo_path)
    if not claimed:
        return
    run.refresh_from_db()
    # its own worktree + branch, so parallel sessions never share a working tree (resumes keep theirs)
    cwd, warning = workspace.prepare(run, cfg.repo_path)
    AgentRun.objects.filter(pk=run.pk).update(cwd=cwd)
    run.cwd = cwd
    if warning:
        event(run, AgentEvent.Kind.STATUS, warning)
    workspace.claim(cfg.repo_path, run, cwd)
    workspace.log(cfg.repo_path, run, 'note' if run.started else 'start',
                  'resumed' if run.started else run.title, branch=workspace.current_branch(cwd))
    cmd, model = agent_cmd(run, cfg)
    mcp_file = cmd[cmd.index('--mcp-config') + 1]
    if not run.started and run.task_id:
        agent_user()  # make sure the account exists before the first comment
        try:
            if run.task.column.status in ('backlog',):
                board.move(run, 'active')
            board.comment(run, f'🤖 Claude picked this up. Follow the session: /app/ai/sessions/{run.pk}', notify=False)
        except ValueError:
            pass
    opening = first_prompt(run)
    rows = pending(run)
    if opening:
        event(run, AgentEvent.Kind.PROMPT, opening)
    error, result_msg, stopped = '', None, False
    try:
        bot = agent_user()  # commits are Claude's own
        session = Session(cmd, cwd, env={'GIT_AUTHOR_NAME': bot.full_name, 'GIT_AUTHOR_EMAIL': bot.email,
                                         'GIT_COMMITTER_NAME': bot.full_name, 'GIT_COMMITTER_EMAIL': bot.email,
                                         'PROJ_ACTOR': workspace.actor_for(run)})
        if opening:
            session.send(opening)
        deliver(session, run, rows)
        if not opening and not rows:
            session.send('Continue where you left off.')
        last_poll = 0.0
        for msg in session.messages():
            if msg is None or time.monotonic() - last_poll > 2:
                last_poll = time.monotonic()
                fresh_db()
                state = AgentRun.objects.filter(pk=run.pk).values('stop_requested').first()
                if not state or state['stop_requested']:
                    session.kill()
                    stopped = True
                    break
                if fresh := pending(run):
                    deliver(session, run, fresh)
            if msg is None:
                continue
            kind = msg.get('type')
            if kind == 'system' and msg.get('subtype') == 'init':
                AgentRun.objects.filter(pk=run.pk).update(started=True, model=msg.get('model') or model)
            elif kind == 'assistant' and not msg.get('parent_tool_use_id'):
                for b in blocks(msg):
                    if b.get('type') == 'text' and b.get('text', '').strip():
                        event(run, AgentEvent.Kind.TEXT, b['text'])
                    elif b.get('type') == 'tool_use':
                        name, detail = tool_summary(b)
                        event(run, AgentEvent.Kind.TOOL, detail, name=name, id=b.get('id'),
                              input=json.dumps(b.get('input'), default=str)[:4000])
            elif kind == 'user' and not msg.get('parent_tool_use_id'):
                for b in blocks(msg):
                    if b.get('type') == 'tool_result':
                        event(run, AgentEvent.Kind.TOOL_RESULT, tool_result_text(b)[:4000], id=b.get('tool_use_id'),
                              is_error=bool(b.get('is_error')))
            elif kind == 'rate_limit_event':
                note_rate_limit(msg)
            elif kind == 'result':
                result_msg = msg
                AgentRun.objects.filter(pk=run.pk).update(
                    turns=F('turns') + int(msg.get('num_turns') or 0),
                    cost_usd=Decimal(str(msg.get('total_cost_usd') or 0)).quantize(Decimal('0.0001')) + (run.cost_usd or 0))
                run.refresh_from_db(fields=['cost_usd'])
                if msg.get('result'):
                    event(run, AgentEvent.Kind.RESULT, str(msg['result']), is_error=bool(msg.get('is_error')))
                # more input waiting (someone wrote mid-turn)? keep going; else let the process finish
                if fresh := pending(run):
                    deliver(session, run, fresh)
                else:
                    session.close_input()
        session.proc.wait()
        if session.proc.returncode not in (0, None) and not stopped and not result_msg:
            error = (''.join(session.stderr).strip() or f'claude exited with {session.proc.returncode}')[-2000:]
        if not stopped and (oom := memory_cap_message()):
            error = oom
    except FileNotFoundError:
        error = 'The claude CLI is not installed on the server.'
    except Exception as e:  # record, so the run never stays "running"
        error = f'{type(e).__name__}: {e}'
    finally:
        Path(mcp_file).unlink(missing_ok=True)
    fresh_db()
    conclude(run.pk, error=error, stopped=stopped, result_msg=result_msg)


@transaction.atomic
def conclude(run_id, error='', stopped=False, result_msg=None):
    from . import board
    run = AgentRun.objects.select_for_update(of=('self',)).select_related('task__column__board__project', 'triggered_by', 'project').get(pk=run_id)
    if pending(run):  # a message arrived after the last turn: go round again
        AgentRun.objects.filter(pk=run.pk).update(status=AgentRun.Status.QUEUED, pid=None)
        transaction.on_commit(start_queued)
        return
    result_text = str((result_msg or {}).get('result') or '')
    if stopped:
        status = AgentRun.Status.STOPPED
        event(run, AgentEvent.Kind.STATUS, 'Stopped.')
    elif error or (result_msg or {}).get('is_error'):
        status = AgentRun.Status.FAILED
        error = error or result_text or 'The session failed.'
        event(run, AgentEvent.Kind.ERROR, error)
    elif run.question:
        status = AgentRun.Status.WAITING
    else:
        status = AgentRun.Status.COMPLETED
        if run.task_id and not run.task_finished and result_text:
            board.comment(run, f'Claude ended the session without marking the ticket finished:\n\n{result_text[:8000]}')
    AgentRun.objects.filter(pk=run.pk).update(status=status, error=error[:5000], result=result_text[:20000], pid=None,
                                              ended_at=timezone.now(), stop_requested=False)
    journal(run, status, result_text or error)
    if run.triggered_by_id and status in (AgentRun.Status.COMPLETED, AgentRun.Status.FAILED):
        from apps.notifications.services import push
        label = f'{board.key_of(run.task)}' if run.task_id else run.title
        push([run.triggered_by], 'task_comment', f'Claude {"finished" if status == "completed" else "failed on"} {label}',
             (result_text or error)[:200], f'/app/ai/sessions/{run.pk}')
    transaction.on_commit(start_queued)


def journal(run, status, text):
    """Tell the shared project journal how the session ended; a finished line of work releases its claim."""
    cfg = ProjectAgent.objects.filter(project_id=run.project_id).first()
    if not cfg or not cfg.repo_path or not run.cwd:
        return
    try:
        branch, commit = workspace.current_branch(run.cwd), workspace.head(run.cwd)
        if status == AgentRun.Status.WAITING:
            workspace.log(cfg.repo_path, run, 'note', f'waiting for an answer: {run.question}', branch=branch)
            return
        kind = 'finish' if status == AgentRun.Status.COMPLETED else 'warning'
        label = {'completed': '', 'failed': 'FAILED: ', 'stopped': 'stopped: '}.get(status, f'{status}: ')
        workspace.log(cfg.repo_path, run, kind, label + (text or '')[:1500], branch=branch, commit=commit)
        workspace.release(cfg.repo_path, run.cwd)
    except Exception:  # the journal is a courtesy; never let it break a session's end
        pass


def fail(run, error):
    AgentRun.objects.filter(pk=run.pk).update(status=AgentRun.Status.FAILED, error=error, ended_at=timezone.now(), pid=None)
    event(run, AgentEvent.Kind.ERROR, error)


# ---------------------------------------------------------------- scheduling

def alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def reap():
    """Runs whose runner process vanished (server reboot, OOM) are marked failed rather than left running."""
    for run in AgentRun.objects.filter(status=AgentRun.Status.RUNNING):
        if not alive(run.pid) and run.updated_at < timezone.now() - timezone.timedelta(seconds=30):
            fail(run, 'The session process ended unexpectedly.')
    ChatConversation.objects.filter(status='running', updated_at__lt=timezone.now() - timezone.timedelta(minutes=10)).update(
        status='error', error='The answer timed out.', pid=None)


def start_queued():
    """Fill free slots (max_parallel_runs) with queued runs, oldest first. While the server is short of memory
    nothing starts; the per-minute tick (tasks.tick) tries again."""
    with transaction.atomic():
        s = AISettings.objects.select_for_update().get_or_create(pk=1)[0]
        free = max(0, s.max_parallel_runs - AgentRun.objects.filter(status=AgentRun.Status.RUNNING).count())
        if free and not isolation.memory_ok(s) and AgentRun.objects.filter(status=AgentRun.Status.QUEUED).exists():
            isolation.note_deferred()
            free = 0
        ids = list(AgentRun.objects.filter(status=AgentRun.Status.QUEUED).order_by('created_at', 'id').values_list('pk', flat=True)[:free])
    for pk in ids:
        launch('agent', pk)


def launch(kind, pk):
    """Start `manage.py ai_run` detached, in its own capped scope (isolation.py), so it survives the request and
    restarts of the site, and can't take the whole server's memory."""
    if settings.AI_RUN_INLINE:
        (run_chat if kind == 'chat' else run_agent)(pk)
        return
    isolation.detach(kind, pk, ['ai_run', kind, str(pk)], runtime_dir('logs') / f'{kind}-{pk}.log')
