from django.contrib.auth import get_user_model
from django.core import signing
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

SALT = 'employee-support-v1'
SECONDS = 600


class SupportAuthentication(JWTAuthentication):
    """A signed, tab-scoped delegation always requires a live administrator JWT."""

    def authenticate(self, request):
        result = super().authenticate(request)
        ticket = request.headers.get('X-Employee-Session')
        if not ticket:
            return result
        if not result or result[0].role != 'super_admin':
            raise PermissionDenied()
        actor, token = result
        try:
            admin_id, employee_id = signing.loads(ticket, salt=SALT, max_age=SECONDS)
        except signing.BadSignature:
            raise PermissionDenied('Employee session expired.')
        if actor.pk != admin_id:
            raise PermissionDenied()
        employee = get_user_model().objects.filter(
            pk=employee_id, is_active=True, is_superuser=False, is_staff=False,
            role__in=['employee', 'manager'],
        ).first()
        if not employee:
            raise PermissionDenied()
        if request.method not in ('GET', 'HEAD', 'OPTIONS') or not request.path.startswith((
            '/api/me/', '/api/dashboard/', '/api/nav-counts/', '/api/org/', '/api/pm/',
            '/api/todos/', '/api/notices/', '/api/calendar/', '/api/inventory/', '/api/attendance/',
            '/api/leave/', '/api/notifications/',
        )):
            raise PermissionDenied('Employee support access is read-only and limited to work tools.')
        request._request.support_actor = actor
        return employee, token
