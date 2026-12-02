from django.db.models import Min
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.permissions.permissions import IsEmployee

from .models import Todo
from .serializers import ReorderSerializer, TodoSerializer

MAX_OPEN = 200


@extend_schema(tags=['To-dos'])
class TodoViewSet(viewsets.ModelViewSet):
    """My personal to-do list (dashboard). Only ever the caller's own items. `?done=0|1` filters."""
    permission_classes = [IsEmployee]
    serializer_class = TodoSerializer
    pagination_class = None
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Todo.objects.none()
        qs = Todo.objects.filter(user=self.request.user)
        done = self.request.query_params.get('done')
        if done in ('0', '1'):
            qs = qs.filter(done=done == '1')
        return qs

    def perform_create(self, serializer):
        mine = Todo.objects.filter(user=self.request.user)
        if mine.filter(done=False).count() >= MAX_OPEN:
            raise ValidationError(f'You have {MAX_OPEN} open to-dos. Finish or clear some first.')
        top = mine.aggregate(m=Min('position'))['m']
        serializer.save(user=self.request.user, position=(top - 1) if top is not None else 0)

    @extend_schema(request=ReorderSerializer, responses={204: None})
    @action(detail=False, methods=['post'])
    def reorder(self, request):
        """Put my to-dos in the order of `ids` (ids that are not mine are ignored)."""
        data = ReorderSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        mine = {t.pk: t for t in Todo.objects.filter(user=request.user, pk__in=data.validated_data['ids'])}
        rows = [mine[i] for i in dict.fromkeys(data.validated_data['ids']) if i in mine]
        for n, t in enumerate(rows):
            t.position = n
        Todo.objects.bulk_update(rows, ['position'])
        return Response(status=204)

    @extend_schema(request=None, responses={200: None})
    @action(detail=False, methods=['post'], url_path='clear-done')
    def clear_done(self, request):
        deleted, _ = Todo.objects.filter(user=request.user, done=True).delete()
        return Response({'deleted': deleted})
