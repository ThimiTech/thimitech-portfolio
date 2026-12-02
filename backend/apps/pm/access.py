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


def can_manage(user, project):
    return user.has_role('hr_admin') or (user.has_role('manager') and project.lead_id == user.pk)


def require_manager(user, project):
    if not can_manage(user, project):
        raise PermissionDenied('Only the project lead or HR/admin can manage this project.')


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
