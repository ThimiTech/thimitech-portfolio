"""Where an agent session works, and the context several sessions share.

Each ticket gets its own git worktree on branch `claude/<key>` under AI_WORKTREE_DIR/<repo name>/, so sessions
running at the same time never switch branches under each other or in the live checkout. What is happening on a
project is kept inside the repo's git directory (never committed, visible from every worktree), in the same format
the server-projects skill's `proj` command uses, so people in a terminal and sessions here read one history:

    <repo>/.git/agents/journal.jsonl   append-only: starts, finishes, questions, decisions, deploys
    <repo>/.git/agents/claims/*.json   one file per line of work in progress

Not a git repo (or git fails)? The session runs in the repo path as before, without a journal."""
import fcntl
import json
import os
import re
import subprocess
from pathlib import Path

from django.conf import settings
from django.utils import timezone


def _git(path, *args, timeout=60):
    p = subprocess.run(['git', '-C', str(path), *args], capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or p.stderr).strip()


def git_dir(repo):
    """The shared git directory of a repo or any of its worktrees; None when it is not a git repo."""
    try:
        code, out = _git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir', timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(out) if code == 0 else None


def state_dir(repo):
    base = git_dir(repo)
    if base is None:
        return None
    path = base / 'agents'
    (path / 'claims').mkdir(parents=True, exist_ok=True)
    return path


def branch_for(run):
    if run.task_id:
        return f'claude/{run.project.key}-{run.task_id}'.lower()
    return f'claude/session-{run.pk}'


def actor_for(run):
    return f'Claude · {run.project.key}-{run.task_id} (session {run.pk})' if run.task_id else f'Claude (session {run.pk})'


def prepare(run, repo):
    """The directory the session runs in. Resumes keep theirs (Claude finds its conversation by directory)."""
    if run.cwd and run.cwd != repo and Path(run.cwd).is_dir():
        return run.cwd, None
    if git_dir(repo) is None:
        return repo, None
    branch = branch_for(run)
    path = Path(settings.AI_WORKTREE_DIR) / Path(repo).name / branch.split('/', 1)[1]
    try:
        if not path.is_dir():
            path.parent.mkdir(parents=True, exist_ok=True)
            _git(repo, 'worktree', 'prune')
            exists = _git(repo, 'rev-parse', '--verify', '--quiet', f'refs/heads/{branch}')[0] == 0
            base = _git(repo, 'symbolic-ref', '--short', 'HEAD')[1] or 'HEAD'
            args = ['worktree', 'add', str(path), branch] if exists else ['worktree', 'add', '-b', branch, str(path), base]
            code, out = _git(repo, *args)
            if code:
                return repo, f'Could not create a worktree ({out[-300:]}); working in the checkout itself.'
    except (OSError, subprocess.SubprocessError) as e:
        return repo, f'Could not create a worktree ({e}); working in the checkout itself.'
    return str(path), None


def current_branch(path):
    try:
        code, out = _git(path, 'rev-parse', '--abbrev-ref', 'HEAD', timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ''
    return out if code == 0 else ''


# ---------------------------------------------------------------- journal & claims

def log(repo, run, kind, text, **extra):
    d = state_dir(repo)
    if d is None:
        return None
    entry = {'ts': timezone.now().isoformat(timespec='seconds'), 'actor': actor_for(run), 'kind': kind,
             'text': text[:2000], 'session': run.pk}
    if run.task_id:
        entry['ticket'] = f'{run.project.key}-{run.task_id}'
    entry.update({k: v for k, v in extra.items() if v not in (None, '', [])})
    with open(d / 'journal.jsonl', 'a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    return entry


def read_log(repo, n=25):
    d = state_dir(repo)
    if d is None or not (d / 'journal.jsonl').exists():
        return []
    rows = []
    for line in (d / 'journal.jsonl').read_text().splitlines()[-n:]:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def _claim_path(d, branch):
    return d / 'claims' / (branch.replace('/', '__') + '.json')


def claim(repo, run, cwd):
    d = state_dir(repo)
    if d is None or cwd == repo:
        return
    branch = current_branch(cwd) or branch_for(run)
    path = _claim_path(d, branch)
    started = timezone.now().isoformat(timespec='seconds')
    if path.exists():
        try:
            started = json.loads(path.read_text()).get('started', started)
        except ValueError:
            pass
    data = {'branch': branch, 'worktree': cwd, 'actor': actor_for(run), 'session': run.pk,
            'ticket': f'{run.project.key}-{run.task_id}' if run.task_id else '', 'paths': [],
            'note': run.title[:200], 'started': started}
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    os.replace(tmp, path)


def release(repo, cwd):
    d = state_dir(repo)
    if d is None or not cwd or cwd == repo:
        return
    branch = current_branch(cwd)
    if branch:
        _claim_path(d, branch).unlink(missing_ok=True)


def claims(repo):
    d = state_dir(repo)
    if d is None:
        return []
    out = []
    for f in sorted((d / 'claims').glob('*.json')):
        try:
            out.append(json.loads(f.read_text()))
        except ValueError:
            pass
    return out


def head(path):
    try:
        return _git(path, 'rev-parse', '--short', 'HEAD', timeout=10)[1]
    except (OSError, subprocess.SubprocessError):
        return ''


def context(repo, cwd, n=25):
    """Plain text for the project_context tool: the live checkout, other work in progress, the journal."""
    if git_dir(repo) is None:
        return 'This project is not a git repository, so there is no shared journal.'
    main = current_branch(repo)
    lines = [f'Live checkout {repo} (production; never edit it): branch {main}, '
             + _git(repo, 'log', '-1', '--format=%h %s (%cr)')[1]]
    deploys = [r for r in read_log(repo, 500) if r.get('kind') == 'deploy' and r.get('ok')]
    if deploys:
        last = deploys[-1]
        lines.append(f'Last deploy: {last.get("commit")} at {last.get("ts")} by {last.get("actor")}')
        pending = _git(repo, 'log', '--oneline', f'{last.get("commit")}..{main}')[1]
        if pending:
            lines.append(f'On {main} but not deployed yet:\n{pending}')
    mine = current_branch(cwd)
    others = [c for c in claims(repo) if c.get('branch') != mine]
    lines.append('\nOther work in progress' + (':' if others else ': none'))
    for c in others:
        ahead = _git(repo, 'log', '--oneline', f'{main}..{c["branch"]}')[1] if main else ''
        lines.append(f'- {c["branch"]} by {c.get("actor")}' + (f' · {c["ticket"]}' if c.get('ticket') else '')
                     + f' since {c.get("started")}: {c.get("note", "")}'
                     + (f'\n  paths: {", ".join(c["paths"])}' if c.get('paths') else '')
                     + (f'\n  commits:\n    ' + ahead.replace('\n', '\n    ') if ahead else ''))
    if mine and main and mine != main:
        behind = _git(repo, 'rev-list', '--count', f'{mine}..{main}')[1]
        if behind not in ('', '0'):
            lines.append(f'\nYour branch {mine} is {behind} commit(s) behind {main}: rebase before you finish if they touch your area.')
    rows = read_log(repo, n)
    lines.append(f'\nShared journal (last {len(rows)}, oldest first):')
    for r in rows:
        tag = ' '.join(x for x in (r.get('ticket'), r.get('branch'), r.get('commit')) if x)
        lines.append(f'- {r.get("ts", "")[:16]} {r.get("kind")} · {r.get("actor")}' + (f' [{tag}]' if tag else '')
                     + f': {r.get("text", "")}')
    return '\n'.join(lines)


SAFE_KIND = re.compile(r'^(note|decision|change|warning)$')
