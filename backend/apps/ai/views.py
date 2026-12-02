"""/api/ai/ — chat, Claude sessions on projects, project set-up, access and status."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.permissions import IsSuperAdmin
from apps.pm.access import can_manage, visible_projects
from apps.pm.models import Task

from . import deploys, isolation, runner, services
from .access import CanChat, CanSeeAgent, agent_user, can_use_project, is_super, runs_visible_to, staff_for_access
from .models import AgentRun, AIAccess, AISettings, ChatConversation, ChatMessage, DeployRun, ProjectAgent
from .serializers import (AgentEventSerializer, AgentRunSerializer, AISettingsSerializer, ChatConversationSerializer,
                          ChatDetailSerializer, DeployRunDetailSerializer, DeployRunSerializer, ProjectAgentSerializer)

TAG = ['Claude AI']


class Busy(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'Claude is busy. Try again in a minute.'


@extend_schema(tags=TAG)
class ChatViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin,
                  viewsets.GenericViewSet):
    """The floating assistant. Conversations are private to their owner."""
    permission_classes = [CanChat]

    def get_queryset(self):
        return ChatConversation.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        return ChatDetailSerializer if self.action == 'retrieve' else ChatConversationSerializer

    def list(self, request, *args, **kwargs):
        return Response(ChatConversationSerializer(self.get_queryset()[:30], many=True).data)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(request=dict, responses=ChatDetailSerializer)
    @action(detail=True, methods=['post'])
    def send(self, request, pk=None):
        text = str(request.data.get('text', '')).strip()
        if not text:
            raise ValidationError({'text': 'Write a message.'})
        if len(text) > 8000:
            raise ValidationError({'text': 'Keep it under 8,000 characters.'})
        busy = services.chat_capacity()  # outside the transaction: the 503 must not roll back `deferred_at`
        if busy:
            raise Busy(busy)
        with transaction.atomic():
            conv = ChatConversation.objects.select_for_update().get(pk=self.get_object().pk)
            if conv.status == 'running':
                raise ValidationError('Claude is still answering.')
            ChatMessage.objects.create(conversation=conv, role='user', text=text)
            conv.status, conv.error, conv.stop_requested = 'running', '', False
            conv.title = conv.title or text.splitlines()[0][:120]
            conv.save()
            transaction.on_commit(lambda: runner.launch('chat', conv.pk))
        conv.refresh_from_db()
        return Response(ChatDetailSerializer(conv).data)

    @extend_schema(request=None, responses=ChatConversationSerializer)
    @action(detail=True, methods=['post'])
    def stop(self, request, pk=None):
        conv = self.get_object()
        ChatConversation.objects.filter(pk=conv.pk, status='running').update(stop_requested=True)
        return Response(ChatConversationSerializer(conv).data)


@extend_schema(tags=TAG)
class OverviewView(APIView):
    """Claude's profile, the subscription login and usage, and session counts."""
    permission_classes = [CanSeeAgent]

    def get(self, request):
        data = services.overview(runs_visible_to(request.user, AgentRun.objects.all()))
        visible = set(visible_projects(request.user).values_list('pk', flat=True))
        data['agent']['projects'] = [p for p in data['agent']['projects'] if p['id'] in visible]
        if not is_super(request.user):  # who is signed in on the server is admin business
            data['cli'] = {k: data['cli'][k] for k in ('installed', 'version', 'logged_in', 'subscription', 'uses_subscription', 'error')}
        return Response(data)


@extend_schema(tags=TAG)
class SettingsView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response({**AISettingsSerializer(AISettings.load()).data, 'agent_clearance': agent_user().clearance})

    def patch(self, request):
        s = AISettings.load()
        ser = AISettingsSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        if 'agent_clearance' in request.data:
            level = request.data['agent_clearance']
            if level not in (1, 2, 3, 4):
                raise ValidationError({'agent_clearance': 'Use 1-4.'})
            bot = agent_user()
            bot.clearance = level
            bot.save(update_fields=['clearance'])
        if request.data.get('refresh_status'):
            services.cli_status(force=True)
        return self.get(request)


@extend_schema(tags=TAG)
class AccessViewSet(viewsets.ViewSet):
    """Super admin: who gets the chat assistant and who may run Claude sessions."""
    permission_classes = [IsSuperAdmin]

    def list(self, request):
        rows = []
        for u in staff_for_access():
            grant = getattr(u, 'ai_access', None)
            rows.append({'id': u.pk, 'name': u.full_name, 'email': u.email, 'role': u.role,
                         'chat': bool(grant and grant.chat) or u.role == 'super_admin',
                         'agent': bool(grant and grant.agent) or u.role == 'super_admin',
                         'always': u.role == 'super_admin'})
        return Response(rows)

    def partial_update(self, request, pk=None):
        user = get_object_or_404(staff_for_access(), pk=pk)
        grant, _ = AIAccess.objects.get_or_create(user=user)
        for field in ('chat', 'agent'):
            if field in request.data:
                if not isinstance(request.data[field], bool):
                    raise ValidationError({field: 'Use true or false.'})
                setattr(grant, field, request.data[field])
        grant.granted_by = request.user
        grant.save()
        return Response({'id': user.pk, 'chat': grant.chat, 'agent': grant.agent})


@extend_schema(tags=TAG)
class ProjectAgentViewSet(viewsets.ViewSet):
    """Per-project set-up, keyed by project id. Read: anyone who can use Claude there. Write: project managers
    (super admin for the server path, permission mode and tools)."""
    permission_classes = [CanSeeAgent]

    def _projects(self, request):
        projects = visible_projects(request.user).filter(archived=False).select_related('lead').order_by('name')
        return [p for p in projects if can_use_project(request.user, p)]

    def _data(self, request, project):
        cfg = services.config_for(project) or ProjectAgent(project=project)
        data = ProjectAgentSerializer(cfg).data
        data.update(project=project.pk, project_name=project.name, project_key=project.key,
                    can_edit=can_manage(request.user, project) or is_super(request.user), can_admin=is_super(request.user),
                    active_runs=project.ai_runs.filter(status__in=AgentRun.ACTIVE).count())
        return data

    def list(self, request):
        return Response([self._data(request, p) for p in self._projects(request)])

    def retrieve(self, request, pk=None):
        project = get_object_or_404(visible_projects(request.user), pk=pk)
        if not can_use_project(request.user, project):
            raise PermissionDenied('You cannot use Claude on this project.')
        return Response(self._data(request, project))

    @transaction.atomic
    def partial_update(self, request, pk=None):
        project = get_object_or_404(visible_projects(request.user), pk=pk)
        if not (can_manage(request.user, project) or is_super(request.user)):
            raise PermissionDenied('Only the project lead or a super admin can set Claude up here.')
        cfg = services.config_for(project)
        ser = ProjectAgentSerializer(cfg or ProjectAgent(project=project), data=request.data, partial=True,
                                     context={'request': request})
        ser.is_valid(raise_exception=True)
        cfg = ser.save(project=project, updated_by=request.user)
        services.enable(project, cfg)
        return Response(self._data(request, project))

    # ------------------------------------------------ production: super admin only

    def _server_project(self, request, pk):
        if not is_super(request.user):
            raise PermissionDenied('Only a super admin can deploy or restart projects.')
        return get_object_or_404(visible_projects(request.user), pk=pk)

    @extend_schema(responses=dict, summary='Server state: proj status, branches ready to ship, recent operations')
    @action(detail=True, methods=['get'])
    def server(self, request, pk=None):
        project = self._server_project(request, pk)
        deploys.reap()
        repo = deploys.repo_of(project)
        registered = deploys.registered(repo)
        runs = DeployRun.objects.filter(project=project).select_related('project', 'started_by')[:15]
        return Response({'project': project.pk, 'project_name': project.name, 'project_key': project.key, 'repo_path': repo,
                         'registered': registered, 'status': deploys.status_text(repo) if registered else '',
                         'branches': deploys.ready_branches(project, repo) if registered else [],
                         'deploys': DeployRunSerializer(runs, many=True).data})

    def _operate(self, request, pk, kind):
        project = self._server_project(request, pk)
        run = deploys.start(project, request.user, kind, str(request.data.get('branch') or ''))
        return Response(DeployRunSerializer(run).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=dict, responses=DeployRunSerializer, summary='Merge a branch into the live checkout and deploy')
    @action(detail=True, methods=['post'])
    def ship(self, request, pk=None):
        return self._operate(request, pk, DeployRun.Kind.SHIP)

    @extend_schema(request=None, responses=DeployRunSerializer, summary='Deploy the live checkout as it is')
    @action(detail=True, methods=['post'])
    def deploy(self, request, pk=None):
        return self._operate(request, pk, DeployRun.Kind.DEPLOY)

    @extend_schema(request=None, responses=DeployRunSerializer, summary="Restart the project's services")
    @action(detail=True, methods=['post'])
    def restart(self, request, pk=None):
        return self._operate(request, pk, DeployRun.Kind.RESTART)


@extend_schema(tags=TAG)
class DeployViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """One ship/deploy/restart with its output (polled while it runs). Super admin only."""
    permission_classes = [IsSuperAdmin]
    serializer_class = DeployRunDetailSerializer

    def get_queryset(self):
        return DeployRun.objects.filter(project__in=visible_projects(self.request.user)).select_related('project', 'started_by')


@extend_schema(tags=TAG)
class RunViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Claude sessions. ?project= ?task= ?status= ?active=1. Detail: ?after=<event id> for new events only."""
    permission_classes = [CanSeeAgent]
    serializer_class = AgentRunSerializer

    def get_queryset(self):
        qs = runs_visible_to(self.request.user, AgentRun.objects.select_related('project', 'triggered_by'))
        p = self.request.query_params
        for field in ('project', 'task'):
            if p.get(field):
                if not p[field].isdigit():
                    raise ValidationError({field: 'Use an id.'})
                qs = qs.filter(**{f'{field}_id': p[field]})
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('active') == '1':
            qs = qs.filter(status__in=[*AgentRun.ACTIVE, AgentRun.Status.WAITING])
        return qs

    def list(self, request, *args, **kwargs):
        runner.reap()
        return Response(AgentRunSerializer(self.get_queryset()[:100], many=True).data)

    def retrieve(self, request, *args, **kwargs):
        run = self.get_object()
        after = request.query_params.get('after', '0')
        events = run.events.select_related('author').filter(id__gt=int(after) if after.isdigit() else 0)
        events = list(events.order_by('-id')[:500])[::-1]
        ship = deploys.ship_info(run.task) if run.task_id and is_super(request.user) else None
        usage = isolation.usage(run.pid) if run.status == AgentRun.Status.RUNNING else None
        return Response({**AgentRunSerializer(run).data, 'events': AgentEventSerializer(events, many=True).data,
                         'can_act': can_use_project(request.user, run.project), 'ship': ship,
                         'usage': usage and {k: usage[k] for k in ('memory', 'tasks', 'limit', 'isolated')}})

    def _actable(self):
        run = self.get_object()
        if not can_use_project(self.request.user, run.project):
            raise PermissionDenied('You cannot act on this session.')
        return run

    @extend_schema(request=dict, responses=AgentRunSerializer)
    def create(self, request):
        """Start a session: {task} works a ticket; {project, prompt} is a free-form session in the project's repo."""
        task_id, project_id = request.data.get('task'), request.data.get('project')
        prompt = str(request.data.get('prompt') or '')[:20000]
        if task_id:
            task = get_object_or_404(Task.objects.filter(column__board__project__in=visible_projects(request.user))
                                     .select_related('column__board__project'), pk=task_id)
            project = task.column.board.project
            if task.type in Task.CONTAINERS:
                raise ValidationError('Modules and epics are planning containers; start Claude on a story, task or bug.')
        elif project_id:
            project, task = get_object_or_404(visible_projects(request.user), pk=project_id), None
        else:
            raise ValidationError('Send a task or a project.')
        if not can_use_project(request.user, project):
            raise PermissionDenied('You need the AI permission, or to lead this project, to start Claude.')
        with transaction.atomic():
            if task and task.assignee_id != agent_user().pk:
                # the ticket now belongs to Claude, as if assigned on the board
                from apps.pm import activity
                before = activity.snapshot(task)
                if not services.ready(project):
                    raise ValidationError('Claude is not set up for this project yet.')
                project.members.add(agent_user())
                task.assignee = agent_user()
                task.save(update_fields=['assignee', 'updated_at'])
                activity.record(task, before, request.user)
            run = services.start_run(project, request.user, task=task, prompt=prompt)
        return Response(AgentRunSerializer(run).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=dict, responses=AgentRunSerializer)
    @action(detail=True, methods=['post'])
    def message(self, request, pk=None):
        run = self._actable()
        with transaction.atomic():
            services.send_message(run, request.user, str(request.data.get('text', '')))
        run.refresh_from_db()
        return Response(AgentRunSerializer(run).data)

    @extend_schema(request=None, responses=AgentRunSerializer)
    @action(detail=True, methods=['post'])
    def stop(self, request, pk=None):
        run = self._actable()
        services.stop(run)
        run.refresh_from_db()
        return Response(AgentRunSerializer(run).data)


@extend_schema(tags=TAG)
class TaskAIView(APIView):
    """For the issue panel: can this person start Claude on this issue, and its sessions so far."""
    permission_classes = []

    def get(self, request, task_id):
        if not request.user.is_authenticated:
            raise PermissionDenied()
        task = get_object_or_404(Task.objects.filter(column__board__project__in=visible_projects(request.user))
                                 .select_related('column__board__project'), pk=task_id)
        project = task.column.board.project
        usable = can_use_project(request.user, project)
        runs = AgentRun.objects.filter(task=task).select_related('project', 'triggered_by')[:5] if usable else []
        return Response({'enabled': bool(services.ready(project)), 'can_start': usable and bool(services.ready(project)),
                         'can_see': usable, 'agent_id': agent_user().pk if services.ready(project) else None,
                         'runs': AgentRunSerializer(runs, many=True).data,
                         'ship': deploys.ship_info(task) if is_super(request.user) and services.ready(project) else None})
