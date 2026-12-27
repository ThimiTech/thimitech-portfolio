from django.db import transaction
from django.db.models import F, Prefetch
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.notifications.services import push
from config.pagination import ServerListMixin
from apps.leave.services import hr_users
from apps.permissions.permissions import IsEmployee, IsHRAdmin
from .models import Category, Asset, Assignment, ResourceRequest
from .services import summary_payload
from .serializers import FulfilSerializer, RequestDecisionSerializer, ResourceRequestSerializer, IssueReportSerializer, MyAssignmentSerializer, CategorySerializer, AssetSerializer, AssignmentSerializer, ReturnSerializer, InventorySummarySerializer


@extend_schema(tags=['Inventory'])
class CategoryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsHRAdmin]
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError('Move the assets to another category before deleting this one.')


@extend_schema(tags=['Inventory'])
class AssetViewSet(ServerListMixin, viewsets.ModelViewSet):
    permission_classes = [IsHRAdmin]
    serializer_class = AssetSerializer
    search_fields = ['tag', 'name', 'serial_number', 'location', 'category__name']
    ordering_fields = ['tag', 'name', 'status', 'category__name', 'purchase_date']
    status_choices = [c for c, _ in Asset._meta.get_field('status').choices]

    def get_queryset(self):
        qs = Asset.objects.select_related('category').prefetch_related(Prefetch('assignments', queryset=Assignment.objects.filter(returned_at__isnull=True).select_related('employee')))
        if self.request.query_params.get("overdue") == "1":
            qs = qs.filter(assignments__returned_at__isnull=True, assignments__due_back__lt=timezone.localdate())
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            qs = qs.select_for_update()
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        asset = self.get_object()
        if Assignment.objects.filter(asset=asset).exists():
            raise ValidationError('Retire assets with assignment history instead of deleting them.')
        return super().destroy(request, *args, **kwargs)


def lock_available(asset_id):
    """Lock an asset row and make sure it can be handed over."""
    asset = Asset.objects.select_for_update().get(pk=asset_id)
    if asset.status != 'available' or asset.assignments.filter(returned_at__isnull=True).exists():
        raise ValidationError({'asset': 'Only available assets can be assigned.'})
    return asset


def handed_over(assignment, actor):
    """After an assignment is saved: tell the employee and mark the asset assigned."""
    asset = assignment.asset
    due = f' Please return it by {assignment.due_back:%d %b %Y}.' if assignment.due_back else ''
    push([assignment.employee], 'asset_assigned', f'{asset.name} ({asset.tag}) was assigned to you',
         f'Handed over by {actor.full_name}.{due}', '/app/my-assets', exclude=actor)
    asset.status = 'assigned'
    asset.save(update_fields=['status', 'updated_at'])


@extend_schema(tags=['Inventory'])
class AssignmentViewSet(ServerListMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsHRAdmin]
    serializer_class = AssignmentSerializer
    search_fields = ['asset__tag', 'asset__name', 'employee__first_name', 'employee__last_name', 'employee__email']
    ordering_fields = ['assigned_at', 'due_back', 'returned_at', 'asset__tag', 'employee__first_name']

    def get_queryset(self):
        qs = Assignment.objects.select_related('employee', 'asset')
        asset = self.request.query_params.get('asset')
        if asset:
            if not asset.isdigit():
                raise ValidationError({'asset': 'Use an asset id.'})
            qs = qs.filter(asset_id=asset)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        lock_available(serializer.validated_data['asset'].pk)
        handed_over(serializer.save(assigned_by=self.request.user), self.request.user)

    @extend_schema(request=ReturnSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=['post'], url_path='return')
    @transaction.atomic
    def return_asset(self, request, pk=None):
        current = self.get_object()
        asset = Asset.objects.select_for_update().get(pk=current.asset_id)
        assignment = Assignment.objects.select_for_update().get(pk=current.pk)
        if assignment.returned_at:
            raise ValidationError('This assignment has already been returned.')
        data = ReturnSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        assignment.returned_at = timezone.now()
        assignment.returned_by = request.user
        assignment.return_note = data.validated_data['return_note']
        assignment.return_condition = data.validated_data['condition']
        assignment.save(update_fields=['returned_at', 'returned_by', 'return_note', 'return_condition'])
        asset.status = assignment.return_condition
        asset.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(assignment).data)


@extend_schema(tags=['Inventory'])
class MyAssignmentViewSet(viewsets.ReadOnlyModelViewSet):
    """My assets: the caller's own assignments, current (returned_at null) first, then history."""
    permission_classes = [IsEmployee]
    serializer_class = MyAssignmentSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Assignment.objects.none()
        return (Assignment.objects.filter(employee=self.request.user).select_related('asset__category')
                .order_by(F('returned_at').desc(nulls_first=True), '-assigned_at'))

    @extend_schema(request=IssueReportSerializer, responses={204: None},
                   summary='Report a problem with an asset you currently hold (notifies HR)')
    @action(detail=True, methods=['post'], url_path='report-issue')
    def report_issue(self, request, pk=None):
        assignment = self.get_object()
        if assignment.returned_at:
            raise ValidationError('You have returned this asset; contact HR directly.')
        data = IssueReportSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        asset = assignment.asset
        # ponytail: notification-only, no issue table; add a model if HR needs to track/resolve issues.
        push(hr_users(), 'asset_issue', f'{request.user.full_name} reported an issue with {asset.name} ({asset.tag})',
             data.validated_data['note'], '/app/inventory', exclude=request.user)
        return Response(status=204)


@extend_schema(tags=['Inventory'])
class SummaryView(APIView):
    permission_classes = [IsHRAdmin]

    @extend_schema(responses=InventorySummarySerializer)
    def get(self, request):
        return Response(summary_payload())


REQUEST_SELECT = ('requester__profile__department', 'category', 'decided_by', 'assignment__asset')


@extend_schema(tags=['Inventory'])
class MyRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Ask for something (a monitor, a desk, water, stationery) and follow it. Cancel while it is still open."""
    permission_classes = [IsEmployee]
    serializer_class = ResourceRequestSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ResourceRequest.objects.none()
        return ResourceRequest.objects.filter(requester=self.request.user).select_related(*REQUEST_SELECT)

    @transaction.atomic
    def perform_create(self, serializer):
        r = serializer.save(requester=self.request.user)
        urgent = 'Urgent: ' if r.urgency == ResourceRequest.Urgency.HIGH else ''
        push(hr_users(), 'resource_requested', f'{urgent}{self.request.user.full_name} asked for {r.quantity} × {r.item}'[:200],
             r.reason[:300], '/app/inventory?tab=Requests', exclude=self.request.user)

    @extend_schema(request=None)
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        r = self.get_object()
        if r.status not in ResourceRequest.OPEN:
            raise ValidationError(f'This request is already {r.status}.')
        r.status = ResourceRequest.Status.CANCELLED
        r.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(r).data)


@extend_schema(tags=['Inventory'])
class RequestViewSet(ServerListMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """HR's queue of resource requests: approve, reject, or fulfil (optionally handing over an available asset)."""
    permission_classes = [IsHRAdmin]
    serializer_class = ResourceRequestSerializer
    search_fields = ['item', 'reason', 'requester__first_name', 'requester__last_name', 'requester__email']
    ordering_fields = ['created_at', 'urgency', 'status', 'item']
    status_choices = ResourceRequest.Status.values

    def get_queryset(self):
        qs = ResourceRequest.objects.select_related(*REQUEST_SELECT)
        if self.request.query_params.get('open') == '1':
            qs = qs.filter(status__in=ResourceRequest.OPEN)
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            qs = qs.select_for_update(of=('self',))
        return qs

    def finish(self, r, status, note, actor, body=''):
        r.status, r.decision_note = status, note
        r.decided_by, r.decided_at = actor, timezone.now()
        if status == ResourceRequest.Status.FULFILLED:
            r.fulfilled_at = r.decided_at
        r.save()
        word = {'approved': 'was approved', 'rejected': 'was declined', 'fulfilled': 'is ready'}[status]
        push([r.requester], 'resource_decided', f'Your request for {r.item} {word}'[:200], note or body, '/app/my-assets',
             exclude=actor)
        return Response(self.get_serializer(r).data)

    @extend_schema(request=RequestDecisionSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        r = self.get_object()
        if r.status != ResourceRequest.Status.PENDING:
            raise ValidationError(f'Only pending requests can be approved; this one is {r.status}.')
        data = RequestDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self.finish(r, ResourceRequest.Status.APPROVED, data.validated_data['note'], request.user)

    @extend_schema(request=RequestDecisionSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        r = self.get_object()
        if r.status not in ResourceRequest.OPEN:
            raise ValidationError(f'This request is already {r.status}.')
        data = RequestDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if not data.validated_data['note'].strip():
            raise ValidationError({'note': 'Say why, so they know what to do next.'})
        return self.finish(r, ResourceRequest.Status.REJECTED, data.validated_data['note'], request.user)

    @extend_schema(request=FulfilSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def fulfil(self, request, pk=None):
        r = self.get_object()
        if r.status not in ResourceRequest.OPEN:
            raise ValidationError(f'This request is already {r.status}.')
        data = FulfilSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        d, body = data.validated_data, ''
        if d.get('asset'):
            asset = lock_available(d['asset'].pk)
            r.assignment = Assignment.objects.create(asset=asset, employee=r.requester, assigned_by=request.user,
                                                     due_back=d.get('due_back'), notes=f'For request: {r.item}'[:500])
            handed_over(r.assignment, request.user)
            body = f'{asset.name} ({asset.tag}) is now assigned to you.'
        return self.finish(r, ResourceRequest.Status.FULFILLED, d['note'], request.user, body)
