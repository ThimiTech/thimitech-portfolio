"""/api/server/ — Server health: live state, history, services, domains, disk, Claude's footprint, access list.
Everything needs a place on the server access list; super admins manage the list."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from . import errors, probe, services, traffic
from .models import DiskSnapshot, ServerAccess, ServerAction
from .tasks import scan_disk

TAG = ['Server health']


class HasServerAccess(BasePermission):
    message = 'You are not on the server access list.'

    def has_permission(self, request, view):
        return services.has_access(request.user)


class CanManageAccess(BasePermission):
    message = 'Only a super admin manages the server access list.'

    def has_permission(self, request, view):
        return services.can_manage_access(request.user)


def action_row(a):
    return {'id': a.pk, 'unit': a.unit, 'operation': a.operation, 'succeeded': a.succeeded, 'output': a.output,
            'user_name': a.user.full_name if a.user else None, 'created_at': a.created_at}


@extend_schema(tags=TAG)
class HealthViewSet(viewsets.ViewSet):
    permission_classes = [HasServerAccess]

    @extend_schema(responses=dict, summary='Now: host, services, heaviest processes, Claude (one ~0.4 s CPU window)')
    @action(detail=False, methods=['get'])
    def live(self, request):
        if not probe.available():
            return Response({'available': False})
        data = services.live()
        data['available'] = True
        data['actions'] = [action_row(a) for a in ServerAction.objects.select_related('user')[:15]]
        return Response(data)

    @extend_schema(responses=dict, summary='5-minute samples: ?hours=24 (max 7 days) &unit= for one service')
    @action(detail=False, methods=['get'])
    def history(self, request):
        hours = request.query_params.get('hours', '24')
        if not hours.isdigit():
            raise ValidationError({'hours': 'Use a number of hours.'})
        return Response(services.history(int(hours), request.query_params.get('unit') or None))

    @extend_schema(responses=dict, summary='Hosted domains: latest check (?fresh=1 checks now) and uptime')
    @action(detail=False, methods=['get'])
    def domains(self, request):
        return Response(services.domain_report(fresh=request.query_params.get('fresh') == '1'))

    @extend_schema(responses=dict, summary='Web traffic from the nginx logs: ?hours=24 (max SERVER_TRAFFIC_DAYS) &host= '
                   '(one domain; empty = the shared log). Reads new log lines first when the last read is over 20 s old.')
    @action(detail=False, methods=['get'])
    def traffic(self, request):
        hours = request.query_params.get('hours', '24')
        if not hours.isdigit() or int(hours) < 1:
            raise ValidationError({'hours': 'Use a number of hours.'})
        traffic.ingest_if_stale()
        host = request.query_params.get('host')
        return Response(traffic.report(int(hours), host if host is not None and len(host) <= 255 else None))

    @extend_schema(responses=dict, summary="Errors and exceptions in the hosted services' journals (?hours=24, max 7 days; "
                   '&unit=), grouped, plus the errors nginx logged')
    @action(detail=False, methods=['get'])
    def errors(self, request):
        hours = request.query_params.get('hours', '24')
        if not hours.isdigit() or int(hours) < 1:
            raise ValidationError({'hours': 'Use a number of hours.'})
        data = dict(errors.report(int(hours), request.query_params.get('unit') or None))
        data['nginx'] = traffic.nginx_error_groups(min(int(hours), 24 * 7))
        return Response(data)

    @extend_schema(responses=dict, summary='Disk: filesystems now, the latest per-project scan and whether one is running')
    @action(detail=False, methods=['get'])
    def disk(self, request):
        snap = DiskSnapshot.objects.select_related('requested_by').first()
        prev = DiskSnapshot.objects.filter(at__lte=timezone.now() - timezone.timedelta(days=1)).first()
        before = {r['path']: r['bytes'] for r in prev.rows} if prev else {}
        rows = [{**r, 'change': r['bytes'] - before[r['path']] if r['path'] in before else None} for r in snap.rows] if snap else []
        return Response({'disks': probe.disks() if probe.available() else [], 'scanning': services.disk_scanning(),
                         'scan': snap and {'at': snap.at, 'seconds': snap.seconds, 'rows': rows, 'compared_to': prev and prev.at,
                                           'requested_by': snap.requested_by.full_name if snap.requested_by else None}})

    @extend_schema(request=None, responses=dict, summary='Measure project sizes now (low priority, takes minutes)')
    @action(detail=False, methods=['post'], url_path='disk/scan')
    def disk_scan(self, request):
        last = DiskSnapshot.objects.first()
        if services.disk_scanning():
            raise ValidationError('A scan is already running.')
        if last and last.at > timezone.now() - timezone.timedelta(minutes=10):
            raise ValidationError('Sizes were measured less than 10 minutes ago.')
        scan_disk.delay(request.user.pk)
        return Response({'scanning': True}, status=status.HTTP_202_ACCEPTED)

    @extend_schema(request=dict, responses=dict, summary='Start, stop, restart or reload a service: {unit, operation}. '
                   'A refusal by systemd still answers 200 with succeeded=false, so the attempt stays on record.')
    @action(detail=False, methods=['post'])
    def operate(self, request):
        a = services.operate(request.user, str(request.data.get('unit', '')), str(request.data.get('operation', '')))
        return Response(action_row(a))

    @extend_schema(responses=dict, summary="A service's recent log lines (?unit=)")
    @action(detail=False, methods=['get'])
    def logs(self, request):
        unit = request.query_params.get('unit', '')
        if unit not in services.discover():
            raise ValidationError({'unit': 'That service is not on the list.'})
        return Response({'unit': unit, 'text': services.logs(unit)})

    @extend_schema(request=dict, responses=dict, summary="Claude's resource limits: memory caps, CPU weight, parallelism")
    @action(detail=False, methods=['get', 'patch'], url_path='ai-limits')
    def ai_limits(self, request):
        from apps.ai.models import AISettings
        if request.method == 'PATCH':
            return Response(services.set_limits(request.data))
        return Response(services.limits(AISettings.load()))

    @extend_schema(request=dict, responses=dict, summary='Force-stop a Claude session/chat {kind: agent|chat, id} or an orphaned scope {scope}')
    @action(detail=False, methods=['post'], url_path='ai-kill')
    def ai_kill(self, request):
        if request.data.get('scope'):
            a = services.kill_scope(request.user, str(request.data['scope']))
        else:
            kind, pk = request.data.get('kind'), request.data.get('id')
            if kind not in ('agent', 'chat') or not isinstance(pk, int):
                raise ValidationError('Send {kind: "agent"|"chat", id}.')
            a = services.kill_ai(request.user, kind, pk)
        return Response(action_row(a))


@extend_schema(tags=TAG)
class AccessViewSet(viewsets.ViewSet):
    """The server access list. Anyone on it can read it; super admins add and remove people (themselves included)."""

    def get_permissions(self):
        if self.action in ('list',):
            return [(HasServerAccess | CanManageAccess)()]
        return [CanManageAccess()]

    def list(self, request):
        grants = ServerAccess.objects.select_related('user', 'granted_by').order_by('user__first_name', 'user__email')
        rows = [{'id': g.user_id, 'name': g.user.full_name, 'email': g.user.email, 'role': g.user.role,
                 'granted_by': g.granted_by.full_name if g.granted_by else None, 'since': g.created_at} for g in grants]
        data = {'people': rows, 'can_manage': services.can_manage_access(request.user)}
        if data['can_manage']:
            taken = {r['id'] for r in rows}
            data['candidates'] = [{'id': u.pk, 'name': u.full_name, 'email': u.email, 'role': u.role}
                                  for u in get_user_model().objects.filter(is_active=True).exclude(role__in=['guest', 'agent'])
                                  .order_by('first_name', 'email') if u.pk not in taken]
        return Response(data)

    @extend_schema(request=dict, responses=dict)
    @transaction.atomic
    def create(self, request):
        user = get_object_or_404(get_user_model().objects.filter(is_active=True).exclude(role__in=['guest', 'agent']),
                                 pk=request.data.get('user'))
        ServerAccess.objects.get_or_create(user=user, defaults={'granted_by': request.user})
        return Response({'id': user.pk}, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        grant = get_object_or_404(ServerAccess, user_id=pk)
        grant.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
