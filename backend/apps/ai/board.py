"""What Claude does on the board, as the Claude account: comment, ask, move, update, split, finish.
Every function is bound to one run and its one task; nothing here reaches another project."""
from django.db import transaction
from django.db.models import Q

from apps.notifications.services import push
from apps.pm import activity
from apps.pm.models import Comment, Task
from apps.pm.views import issue_link

from .access import agent_user
from .models import AgentEvent, AgentRun

STATUSES = {'backlog': 'Backlog / to do', 'active': 'In progress', 'review': 'In review', 'done': 'Done'}
FIELDS = {'priority', 'estimate', 'labels', 'blocker'}


def key_of(task):
    return activity.key_of(task)


def describe(task, comments=20):
    """The ticket as plain text for the agent."""
    project = task.column.board.project
    lines = [f'{key_of(task)} · {task.get_type_display()} · {task.title}',
             f'Project: {project.name} ({project.key})',
             f'Status: {task.column.name} ({task.column.status}) · Priority: {task.priority}'
             + (f' · Estimate: {task.estimate}' if task.estimate else '')
             + (f' · Due: {task.due_date}' if task.due_date else ''),
             f'Reporter: {task.created_by.full_name}' + (f' · Assignee: {task.assignee.full_name}' if task.assignee else '')]
    if task.labels:
        lines.append('Labels: ' + ', '.join(task.labels))
    if task.parent_id:
        p = task.parent
        lines.append(f'Parent: {key_of(p)} {p.get_type_display()} "{p.title}"' + (f'\n  {p.description[:1500]}' if p.description else ''))
    if task.blocker:
        lines.append(f'Blocker: {task.blocker}')
    blocked = list(task.blocked_by.select_related('column'))
    if blocked:
        lines.append('Blocked by: ' + ', '.join(f'{key_of(b)} ({b.column.status})' for b in blocked))
    kids = list(task.children.select_related('column'))
    if kids:
        lines.append('Sub-items:\n' + '\n'.join(f'  - {key_of(k)} [{k.column.status}] {k.title}' for k in kids))
    lines.append('\nDescription:\n' + (task.description.strip() or '(none)'))
    notes = list(task.comments.select_related('author').order_by('-created_at')[:comments])[::-1]
    if notes:
        lines.append('\nComments (oldest first):')
        lines += [f'- {c.author.full_name} at {c.created_at:%Y-%m-%d %H:%M}: {c.body}' for c in notes]
    return '\n'.join(lines)


def _people(task, run):
    return [task.created_by, task.assignee, run.triggered_by]


@transaction.atomic
def comment(run, body, notify=True):
    task = run.task
    bot = agent_user()
    c = Comment.objects.create(task=task, author=bot, body=body[:10000])
    if notify:
        push(_people(task, run), 'task_comment', f'Claude commented on {key_of(task)}', body[:200], issue_link(task), exclude=bot)
    return c


def column_for(task, status):
    return (task.column.board.columns.filter(status=status).order_by('position', 'id').first())


@transaction.atomic
def move(run, status):
    task = Task.objects.select_for_update().get(pk=run.task_id)
    if status not in STATUSES:
        raise ValueError(f'Use one of: {", ".join(STATUSES)}.')
    if task.type in Task.CONTAINERS:
        raise ValueError('Modules and epics are planning containers; they are not moved on the board.')
    target = column_for(task, status)
    if target is None:
        raise ValueError(f'This board has no "{STATUSES[status]}" column.')
    if target.pk == task.column_id:
        return task
    before = activity.snapshot(task)
    task.column = target
    task.save(update_fields=['column', 'updated_at'])
    activity.record(task, before, agent_user())
    return task


@transaction.atomic
def update(run, **fields):
    task = Task.objects.select_for_update().get(pk=run.task_id)
    before = activity.snapshot(task)
    if 'priority' in fields:
        if fields['priority'] not in ('low', 'medium', 'high', 'urgent'):
            raise ValueError('priority: low, medium, high or urgent.')
        task.priority = fields['priority']
    if 'estimate' in fields:
        est = fields['estimate']
        if est is not None and (not isinstance(est, int) or not 0 <= est <= 1000):
            raise ValueError('estimate: a whole number of points (0-1000) or null.')
        task.estimate = est
    if 'labels' in fields:
        labels = fields['labels']
        if not isinstance(labels, list) or len(labels) > 12 or any(not isinstance(x, str) or not x.strip() or len(x) > 40 for x in labels):
            raise ValueError('labels: at most 12 short text labels.')
        task.labels = [x.strip() for x in labels]
    if 'blocker' in fields:
        task.blocker = (fields['blocker'] or '')[:300]
    task.save()
    activity.record(task, before, agent_user())
    return task


@transaction.atomic
def subtask(run, title, description=''):
    """A child item one level down (story → task, epic → story), assigned to Claude, in the backlog column."""
    parent = run.task
    child_type = {'module': 'epic', 'epic': 'story', 'story': 'task'}.get(parent.type)
    if child_type is None:
        raise ValueError(f'A {parent.type} cannot have sub-items; add a comment instead.')
    column = column_for(parent, 'backlog') or parent.column
    bot = agent_user()
    task = Task.objects.create(title=title[:200], description=description[:20000], type=child_type, parent=parent,
                               column=column, assignee=bot, created_by=bot, sprint=parent.sprint,
                               position=activity.next_position(parent.column.board.project))
    activity.created(task, bot)
    return task


@transaction.atomic
def ask(run, question):
    """Post the question on the ticket and park the session until someone answers."""
    comment(run, f'❓ Question from Claude:\n\n{question}\n\n_Reply in a comment (or in the session) and Claude will continue._')
    AgentRun.objects.filter(pk=run.pk).update(question=question[:5000])
    AgentEvent.objects.create(run=run, kind=AgentEvent.Kind.QUESTION, text=question[:5000])


@transaction.atomic
def finish(run, summary, status):
    comment(run, f'✅ Claude finished this.\n\n{summary}')
    task = move(run, status)
    AgentRun.objects.filter(pk=run.pk).update(task_finished=True)
    return task


def project_tasks(run, status='', text='', limit=40):
    qs = (Task.objects.filter(column__board__project=run.project).select_related('column', 'assignee')
          .order_by('position', 'id'))
    if status:
        qs = qs.filter(column__status=status)
    for term in text.split()[:6]:
        qs = qs.filter(Q(title__icontains=term) | Q(description__icontains=term))
    return [f'{key_of(t)} [{t.column.status}] {t.get_type_display()}: {t.title}'
            + (f' (assignee {t.assignee.full_name})' if t.assignee else '') for t in qs[:limit]]
