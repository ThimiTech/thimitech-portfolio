from django.db.models import Case, F, IntegerField, Q, Value, When
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from .models import Project, Task


def project_people(project):
    """Everyone who can open the project: its lead, its members, and HR/admin (who see every project)."""
    from django.contrib.auth import get_user_model
    return (get_user_model().objects.filter(Q(pk=project.lead_id) | Q(work_projects=project) | Q(role__in=['hr_admin', 'super_admin']),
                                            is_active=True).exclude(role='guest').distinct())


def visible_projects(user):
    if not user.is_authenticated or not user.has_role('employee'):
        return Project.objects.none()
    if user.has_role('hr_admin'):
        return Project.objects.all()
    return Project.objects.filter(Q(lead=user) | Q(members=user)).distinct()


# Project roles, ascending. Each includes everything below it.
#   viewer     reads the project and comments
#   developer  + moves their own issues; creates notes, docs, meetings, whiteboards
#   lead_dev   + runs the board: creates, edits, assigns and deletes any issue; sprints, ranking, import,
#                milestones and links; starts Claude on issues
#   head       + project settings, team and roles, boards and columns, publishing, Claude set-up,
#                deleting other people's notes and documents
# The project's `lead` and HR/admin are always head.
ROLE_RANK = {'viewer': 0, 'developer': 1, 'lead_dev': 2, 'head': 3}


def project_role(user, project):
    """`user`'s role on `project` ('head' | 'lead_dev' | 'developer' | 'viewer'), or None when not on it.
    Reads prefetched `memberships` when the queryset has them."""
    if not getattr(user, 'is_authenticated', False) or not user.has_role('employee'):
        return None
    if user.has_role('hr_admin') or project.lead_id == user.pk:
        return 'head'
    if 'memberships' in getattr(project, '_prefetched_objects_cache', {}):
        return next((m.role for m in project.memberships.all() if m.user_id == user.pk), None)
    return project.memberships.filter(user=user).values_list('role', flat=True).first()


def has_project_role(user, project, minimum):
    role = project_role(user, project)
    return role is not None and ROLE_RANK[role] >= ROLE_RANK[minimum]


def can_manage(user, project):
    """Project head: settings, team and roles, boards and columns, publishing, Claude set-up."""
    return has_project_role(user, project, 'head')


def can_plan(user, project):
    """Lead developer or head: create, edit, assign and delete any issue; sprints, ranking, import."""
    return has_project_role(user, project, 'lead_dev')


def can_contribute(user, project):
    """Developer and up: move their own issues and add notes, documents, meetings and whiteboards."""
    return has_project_role(user, project, 'developer')


def require_manager(user, project):
    if not can_manage(user, project):
        raise PermissionDenied('Only the project head can change this.')


def require_planner(user, project):
    if not can_plan(user, project):
        raise PermissionDenied('Only the project head or a lead developer can change the board.')


def require_contributor(user, project):
    if not can_contribute(user, project):
        raise PermissionDenied('Viewers can read this project and comment, but not change it.')


def planned_projects(user):
    """Projects where `user` runs the board (lead developer or head)."""
    if not user.is_authenticated or not user.has_role('employee'):
        return Project.objects.none()
    if user.has_role('hr_admin'):
        return Project.objects.all()
    return Project.objects.filter(Q(lead=user) | Q(memberships__user=user, memberships__role__in=['head', 'lead_dev'])).distinct()


PRIORITY_ORDER = Case(*(When(priority=p, then=Value(i)) for i, p in enumerate(('urgent', 'high', 'medium', 'low'))),
                      default=Value(9), output_field=IntegerField())


def open_tasks_for(user):
    """Unfinished tasks assigned to `user` on active projects they can see, soonest due (then most urgent) first."""
    return (Task.objects.filter(assignee=user, column__board__project__in=visible_projects(user).filter(archived=False))
            .exclude(column__status='done')
            .select_related('column__board__project', 'assignee', 'milestone')
            .order_by(F('due_date').asc(nulls_last=True), PRIORITY_ORDER, 'id'))


def my_tasks_summary(user, limit=5):
    """{open, overdue, items[<=limit]} for the dashboard."""
    from .serializers import TaskSerializer
    qs = open_tasks_for(user)
    return {
        'open': qs.count(),
        'overdue': qs.filter(due_date__lt=timezone.localdate()).count(),
        'items': TaskSerializer(qs[:limit], many=True).data,
    }


def pinned_projects(user):
    """Projects `user` pinned to the dashboard (still visible to them), pin order, with delivery at a glance."""
    from django.db.models import Count
    from .models import Column, Sprint
    work = Q(boards__columns__tasks__type__in=[t for t in Task.RANK if t not in Task.CONTAINERS])
    open_cols = [c for c in Column.Status.values if c != 'done']
    mine = work & Q(boards__columns__tasks__assignee=user, boards__columns__status__in=open_cols)
    projects = (visible_projects(user).filter(pins__user=user)
                .annotate(total=Count('boards__columns__tasks', filter=work, distinct=True),
                          done=Count('boards__columns__tasks', filter=work & Q(boards__columns__status='done'), distinct=True),
                          mine=Count('boards__columns__tasks', filter=mine, distinct=True))
                .order_by('pins__created_at').select_related('lead'))
    sprints = {s.project_id: s for s in Sprint.objects.filter(project__in=projects, status='active')}
    return [{
        'id': p.pk, 'name': p.name, 'key': p.key, 'health': p.health, 'archived': p.archived, 'due_date': p.due_date,
        'lead': p.lead.full_name if p.lead else '',
        'progress': {'total': p.total, 'done': p.done, 'percent': round(p.done / p.total * 100) if p.total else 0},
        'my_open': p.mine,
        'sprint': {'name': s.name, 'end_date': s.end_date} if (s := sprints.get(p.pk)) else None,
    } for p in projects]
