"""The tools Claude gets, served over MCP (JSON-RPC on stdio) by `manage.py ai_mcp <token>`.

The token is signed by this server and names either a chat (a person) or an agent run. Chat tools call the
platform's own API in-process *as that person*, so they see exactly what the person's pages would show.
Agent tools act on the run's one ticket as the Claude account."""
import json
import sys

from django.contrib.auth import get_user_model
from django.core import signing

SALT = 'apps.ai.mcp'
MAX_OUT = 40_000
DENIED = ('/api/token', '/api/ai/', '/api/schema', '/api/docs', '/api/register', '/api/password-reset',
          '/api/mail/connect', '/api/mail/callback', '/api/drive/shared/')


def make_token(**payload):
    return signing.dumps(payload, salt=SALT, compress=True)


def read_token(token, max_age=60 * 60 * 24):
    return signing.loads(token, salt=SALT, max_age=max_age)


def _schema(props=None, required=()):
    return {'type': 'object', 'properties': props or {}, 'required': list(required), 'additionalProperties': False}


def _clip(text):
    return text if len(text) <= MAX_OUT else text[:MAX_OUT] + f'\n… [cut: {len(text) - MAX_OUT} more characters]'


# ---------------------------------------------------------------- chat: read the workspace as the person

CHAT_TOOLS = [
    {'name': 'search_workspace', 'description': 'Search people, projects, tasks (e.g. "WALK-12"), notes, documents and notices '
     'the user can see. Returns label, kind and an app link for each hit.',
     'inputSchema': _schema({'query': {'type': 'string', 'description': 'At least 2 characters'}}, ['query'])},
    {'name': 'api_get', 'description': 'GET any read endpoint of the Thimi Tech platform API as the signed-in user. '
     'Returns JSON. 403/404 means the user may not see it: say so, never guess the content.',
     'inputSchema': _schema({'path': {'type': 'string', 'description': 'Path starting with /api/, e.g. /api/leave/balances/'},
                             'params': {'type': 'object', 'description': 'Query parameters', 'additionalProperties': {'type': 'string'}}},
                            ['path'])},
]


def _api_get(user, path, params=None):
    from rest_framework.test import APIClient
    if not isinstance(path, str) or not path.startswith('/api/') or '..' in path or '//' in path[1:]:
        return 'Use a path that starts with /api/.', True
    path = path.split('#')[0]
    if path.startswith(DENIED):
        return 'That endpoint is not available to the assistant.', True
    client = APIClient()
    client.force_authenticate(user)
    params = {str(k): str(v) for k, v in (params or {}).items()} if isinstance(params, dict) else {}
    resp = client.get(path, params, secure=True, HTTP_HOST='localhost')
    ctype = resp.get('Content-Type', '')
    if resp.status_code in (401, 403):
        return f'HTTP {resp.status_code}: the user is not allowed to see this.', True
    if resp.status_code == 404:
        return 'HTTP 404: not found, or the user may not see it.', True
    if 'json' in ctype:
        body = json.dumps(resp.json(), ensure_ascii=False, separators=(',', ':'), default=str)
    elif ctype.startswith('text/'):
        body = b''.join(resp.streaming_content).decode('utf-8', 'replace') if resp.streaming else resp.content.decode('utf-8', 'replace')
    else:
        return f'HTTP {resp.status_code}: a {ctype or "binary"} file the assistant cannot read.', resp.status_code >= 400
    return _clip(f'HTTP {resp.status_code}\n{body}'), resp.status_code >= 400


def chat_call(claims, name, args):
    from .access import can_chat
    user = get_user_model().objects.filter(pk=claims.get('user'), is_active=True).first()
    if user is None or not can_chat(user):  # re-checked on every call: revoking access stops a live chat
        return 'The assistant is turned off for this user.', True
    if name == 'search_workspace':
        return _api_get(user, '/api/search/', {'q': str(args.get('query', ''))[:80]})
    if name == 'api_get':
        return _api_get(user, args.get('path'), args.get('params'))
    return f'Unknown tool {name}.', True


# ---------------------------------------------------------------- agent: one ticket, as Claude

AGENT_TOOLS = [
    {'name': 'get_task', 'description': 'Read your ticket: fields, parent, sub-items, blockers and the latest comments.',
     'inputSchema': _schema()},
    {'name': 'list_project_tasks', 'description': 'List issues on this project, optionally by status (backlog, active, review, done) '
     'or words in the title/description.',
     'inputSchema': _schema({'status': {'type': 'string', 'enum': ['', 'backlog', 'active', 'review', 'done']},
                             'search': {'type': 'string'}})},
    {'name': 'add_comment', 'description': 'Post a progress note on your ticket (markdown). Use for meaningful updates, not every step.',
     'inputSchema': _schema({'body': {'type': 'string'}}, ['body'])},
    {'name': 'ask_question', 'description': 'Ask the reporter a blocking question on the ticket. After calling it, END YOUR TURN '
     'immediately; the session resumes with their answer.',
     'inputSchema': _schema({'question': {'type': 'string'}}, ['question'])},
    {'name': 'move_task', 'description': 'Move your ticket to a board column by status.',
     'inputSchema': _schema({'status': {'type': 'string', 'enum': ['backlog', 'active', 'review', 'done']}}, ['status'])},
    {'name': 'update_task', 'description': 'Set fields on your ticket: priority, estimate (points), labels, blocker (free text; "" clears).',
     'inputSchema': _schema({'priority': {'type': 'string', 'enum': ['low', 'medium', 'high', 'urgent']},
                             'estimate': {'type': ['integer', 'null']},
                             'labels': {'type': 'array', 'items': {'type': 'string'}},
                             'blocker': {'type': 'string'}})},
    {'name': 'create_subtask', 'description': 'Split work: create a child item under your ticket, assigned to you.',
     'inputSchema': _schema({'title': {'type': 'string'}, 'description': {'type': 'string'}}, ['title'])},
    {'name': 'project_context', 'description': 'What else is happening on this project: other Claude sessions (running, '
     'queued, waiting) and their tickets/branches, recently finished sessions, the live checkout and deploy state, and the '
     'shared journal people and agents write to. Call it before you start, and again before you finish.',
     'inputSchema': _schema()},
    {'name': 'log_note', 'description': 'Add a line to the shared project journal that other agents and people read: a decision, '
     'a change others must know about (schema, API, shared code, config), or a warning. Not for routine progress.',
     'inputSchema': _schema({'text': {'type': 'string'},
                             'kind': {'type': 'string', 'enum': ['note', 'decision', 'change', 'warning']}}, ['text'])},
    {'name': 'complete_task', 'description': 'Finish: posts your summary (what changed, files, how it was verified, branch/commit) '
     'as a comment and moves the ticket to its finished column. Call once, at the very end.',
     'inputSchema': _schema({'summary': {'type': 'string'}}, ['summary'])},
]


def agent_call(claims, name, args):
    from . import board
    from .models import AgentRun
    from .runner import finish_status
    run = AgentRun.objects.select_related('task__column__board__project', 'project', 'triggered_by').filter(pk=claims.get('run')).first()
    if run is None or run.status not in (AgentRun.Status.RUNNING,):
        return 'This session is no longer active.', True
    if name == 'project_context':
        return project_context(run), False
    if name == 'log_note':
        return log_note(run, str(args.get('text') or ''), str(args.get('kind') or 'note'))
    if run.task_id is None and name != 'list_project_tasks':
        return 'This session has no ticket; report in your reply instead.', True
    try:
        if name == 'get_task':
            return board.describe(run.task), False
        if name == 'list_project_tasks':
            rows = board.project_tasks(run, str(args.get('status') or ''), str(args.get('search') or ''))
            return '\n'.join(rows) or 'No matching issues.', False
        if name == 'add_comment':
            board.comment(run, str(args['body']))
            return 'Comment posted.', False
        if name == 'ask_question':
            board.ask(run, str(args['question']))
            return ('Question posted on the ticket. Stop now: end your turn without further tool calls. '
                    'You will be resumed with the answer.'), False
        if name == 'move_task':
            task = board.move(run, str(args['status']))
            return f'Moved to "{task.column.name}".', False
        if name == 'update_task':
            board.update(run, **{k: v for k, v in args.items() if k in board.FIELDS})
            return 'Updated.', False
        if name == 'create_subtask':
            task = board.subtask(run, str(args['title']), str(args.get('description') or ''))
            return f'Created {board.key_of(task)}.', False
        if name == 'complete_task':
            task = board.finish(run, str(args['summary']), finish_status(run))
            return f'Done: the ticket is now in "{task.column.name}". End your turn.', False
    except (ValueError, KeyError) as e:
        return f'Error: {e}', True
    return f'Unknown tool {name}.', True


def project_context(run):
    from . import workspace
    from .models import AgentRun, ProjectAgent
    cfg = ProjectAgent.objects.filter(project_id=run.project_id).first()
    key = lambda r: f'{r.project.key}-{r.task_id}' if r.task_id else f'session {r.pk}'
    others = (AgentRun.objects.filter(project_id=run.project_id, status__in=['queued', 'running', 'waiting'])
              .exclude(pk=run.pk).select_related('project', 'triggered_by').order_by('created_at'))
    lines = [f'You are session {run.pk}' + (f' on {key(run)}' if run.task_id else '') + f', working in {run.cwd or "?"}.',
             '', 'Other Claude sessions on this project' + (':' if others else ': none')]
    for r in others:
        lines.append(f'- {key(r)} "{r.title}" [{r.status}] in {r.cwd or "(not started)"}'
                     + (f', started by {r.triggered_by.full_name}' if r.triggered_by else '')
                     + (f'; waiting on: {r.question[:200]}' if r.question else ''))
    done = (AgentRun.objects.filter(project_id=run.project_id, status__in=['completed', 'failed'])
            .exclude(pk=run.pk).select_related('project').order_by('-ended_at')[:6])
    if done:
        lines += ['', 'Recently finished sessions:']
        lines += [f'- {key(r)} "{r.title}" [{r.status}] {r.ended_at:%Y-%m-%d %H:%M}: '
                  + (r.result or r.error or '').replace('\n', ' ')[:300] for r in done]
    if cfg and cfg.repo_path:
        lines += ['', workspace.context(cfg.repo_path, run.cwd or cfg.repo_path)]
    return _clip('\n'.join(lines))


def log_note(run, text, kind):
    from . import workspace
    from .models import ProjectAgent
    if not text.strip():
        return 'Write the note.', True
    if not workspace.SAFE_KIND.match(kind):
        return 'kind: note, decision, change or warning.', True
    cfg = ProjectAgent.objects.filter(project_id=run.project_id).first()
    if not cfg or not cfg.repo_path or not run.cwd:
        return 'This project has no shared journal.', True
    entry = workspace.log(cfg.repo_path, run, kind, text.strip(), branch=workspace.current_branch(run.cwd),
                          commit=workspace.head(run.cwd))
    return ('Logged.' if entry else 'This project is not a git repository, so there is no shared journal.'), entry is None


# ---------------------------------------------------------------- protocol

def serve(token, stdin=sys.stdin, stdout=sys.stdout):
    from apps.audit.context import system_context
    claims = read_token(token)
    tools, call = (CHAT_TOOLS, chat_call) if claims.get('mode') == 'chat' else (AGENT_TOOLS, agent_call)

    def send(msg):
        stdout.write(json.dumps(msg) + '\n')
        stdout.flush()

    for line in stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        mid, method = msg.get('id'), msg.get('method')
        if mid is None:  # notifications (initialized, cancelled) need no answer
            continue
        if method == 'initialize':
            result = {'protocolVersion': (msg.get('params') or {}).get('protocolVersion', '2025-06-18'),
                      'capabilities': {'tools': {}}, 'serverInfo': {'name': 'thimi', 'version': '1.0'}}
        elif method == 'tools/list':
            result = {'tools': tools}
        elif method == 'tools/call':
            params = msg.get('params') or {}
            try:
                with system_context(f'ai:{claims.get("mode")}'):
                    text, is_error = call(claims, params.get('name'), params.get('arguments') or {})
            except Exception as e:  # report, never crash the session
                text, is_error = f'Tool failed: {type(e).__name__}: {e}', True
            from .runner import fresh_db
            fresh_db()
            result = {'content': [{'type': 'text', 'text': text}], 'isError': is_error}
        elif method == 'ping':
            result = {}
        else:
            send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': f'Unknown method {method}'}})
            continue
        send({'jsonrpc': '2.0', 'id': mid, 'result': result})
