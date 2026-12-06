"""Who may use Claude, and the Claude bot account."""
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.permissions import BasePermission

from apps.pm.access import can_plan, planned_projects, visible_projects


def _grant(user):
    return getattr(user, 'ai_access', None) if user.pk else None


def is_super(user):
    return user.is_authenticated and user.has_role('super_admin') and user.role != 'agent'


def is_staff_member(user):
    return user.is_authenticated and user.is_active and user.role not in ('guest', 'agent') and user.has_role('employee')


def can_chat(user):
    if not is_staff_member(user):
        return False
    grant = _grant(user)
    return is_super(user) or bool(grant and grant.chat)


def can_agent(user):
    """The AI permission for sessions: start and watch them on any project the person can open."""
    if not is_staff_member(user):
        return False
    grant = _grant(user)
    return is_super(user) or bool(grant and grant.agent)


def leads_any(user):
    """Runs a board somewhere (project head or lead developer), or HR/admin."""
    return is_staff_member(user) and (user.has_role('hr_admin') or planned_projects(user).filter(archived=False).exists())


def can_use_project(user, project):
    """Start, watch and talk to Claude on this project: super admin, its head and lead developers, or the AI permission."""
    if not is_staff_member(user) or not visible_projects(user).filter(pk=project.pk).exists():
        return False
    return is_super(user) or can_plan(user, project) or can_agent(user)


def runs_visible_to(user, qs):
    if is_super(user):
        return qs
    if not is_staff_member(user):
        return qs.none()
    projects = visible_projects(user)
    if can_agent(user):
        return qs.filter(project__in=projects)
    return qs.filter(project__in=planned_projects(user))


def flags(user):
    """What the shell shows: the chat bubble, the Claude page, the admin controls."""
    if not getattr(user, 'is_authenticated', False):
        return {'chat': False, 'agent': False, 'lead': False, 'manage': False}
    return {'chat': can_chat(user), 'agent': can_agent(user), 'lead': leads_any(user), 'manage': is_super(user)}


class CanChat(BasePermission):
    message = 'An admin has not turned on the AI assistant for you.'

    def has_permission(self, request, view):
        return can_chat(request.user)


class CanSeeAgent(BasePermission):
    """The Claude page: the AI permission, a project head or lead developer, or super admin."""
    message = 'You need the AI permission, or to be a project head or lead developer.'

    def has_permission(self, request, view):
        u = request.user
        return can_agent(u) or leads_any(u)


def agent_user():
    """The "Claude" account issues are assigned to. Created on first use; it can never sign in."""
    from .models import AISettings
    s = AISettings.load()
    if s.agent_user_id:
        return s.agent_user
    User = get_user_model()
    email = settings.AI_AGENT_EMAIL
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        username, n = 'claude', 1
        while User.objects.filter(username=username).exists():
            n += 1
            username = f'claude{n}'
        user = User(email=email, username=username, first_name='Claude', last_name='', role='agent')
        user.set_unusable_password()
        user.save()
    s.agent_user = user
    s.save(update_fields=['agent_user'])
    return user


def is_agent(user):
    return bool(user) and getattr(user, 'role', None) == 'agent'


def staff_for_access():
    return (get_user_model().objects.filter(is_active=True).exclude(role__in=['guest', 'agent'])
            .select_related('ai_access').order_by('first_name', 'last_name', 'email'))
