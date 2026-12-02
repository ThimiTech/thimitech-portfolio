from rest_framework import serializers

from apps.pm.serializers import name_of

from .models import AgentEvent, AgentRun, AISettings, ChatConversation, ChatMessage, DeployRun, ProjectAgent
from .services import validate_repo_path


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ['id', 'role', 'text', 'tools', 'created_at']


class ChatConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatConversation
        fields = ['id', 'title', 'status', 'error', 'created_at', 'updated_at']
        read_only_fields = fields


class ChatDetailSerializer(ChatConversationSerializer):
    messages = serializers.SerializerMethodField()

    class Meta(ChatConversationSerializer.Meta):
        fields = ChatConversationSerializer.Meta.fields + ['messages']
        read_only_fields = fields

    def get_messages(self, conv) -> list:
        rows = list(conv.messages.order_by('-id')[:200])[::-1]
        return ChatMessageSerializer(rows, many=True).data


class ProjectAgentSerializer(serializers.ModelSerializer):
    """Leads edit how Claude works; only a super admin edits where it runs and what it may execute."""
    ADMIN_ONLY = ('repo_path', 'permission_mode', 'allowed_tools')

    project_name = serializers.CharField(source='project.name', read_only=True)
    project_key = serializers.CharField(source='project.key', read_only=True)
    updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectAgent
        fields = ['project', 'project_name', 'project_key', 'enabled', 'repo_path', 'model', 'permission_mode',
                  'allowed_tools', 'instructions', 'finish_status', 'auto_start', 'updated_by_name', 'updated_at']
        read_only_fields = ['project', 'updated_at']

    def get_updated_by_name(self, cfg) -> str | None:
        return name_of(cfg.updated_by)

    def validate_repo_path(self, value):
        return validate_repo_path(value)

    def validate_model(self, value):
        return value.strip()

    def validate(self, attrs):
        from .access import is_super
        if not is_super(self.context['request'].user):
            for field in self.ADMIN_ONLY:
                if field in attrs and attrs[field] != getattr(self.instance, field, None):
                    raise serializers.ValidationError({field: 'Only a super admin can change this.'})
        repo = attrs.get('repo_path', getattr(self.instance, 'repo_path', ''))
        if attrs.get('enabled', getattr(self.instance, 'enabled', False)) and not repo:
            raise serializers.ValidationError({'enabled': 'Set the project path on the server first (super admin).'})
        return attrs


class AgentRunSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source='project.name', read_only=True)
    task_key = serializers.SerializerMethodField()
    triggered_by_name = serializers.SerializerMethodField()
    link = serializers.SerializerMethodField()

    class Meta:
        model = AgentRun
        fields = ['id', 'project', 'project_name', 'task', 'task_key', 'title', 'status', 'model', 'triggered_by',
                  'triggered_by_name', 'question', 'task_finished', 'result', 'error', 'cost_usd', 'turns',
                  'created_at', 'started_at', 'ended_at', 'updated_at', 'link', 'session_id', 'cwd']
        read_only_fields = fields

    def get_task_key(self, run) -> str | None:
        return f'{run.project.key}-{run.task_id}' if run.task_id else None

    def get_triggered_by_name(self, run) -> str | None:
        return name_of(run.triggered_by)

    def get_link(self, run) -> str | None:
        return f'/app/projects/{run.project_id}/work?issue={run.project.key}-{run.task_id}' if run.task_id else None


class AgentEventSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = AgentEvent
        fields = ['id', 'kind', 'text', 'data', 'author_name', 'delivered', 'created_at']

    def get_author_name(self, ev) -> str | None:
        return name_of(ev.author)


class AISettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AISettings
        fields = ['chat_model', 'agent_model', 'max_parallel_runs']

    def validate_max_parallel_runs(self, value):
        if not 1 <= value <= 10:
            raise serializers.ValidationError('Between 1 and 10.')
        return value


class DeployRunSerializer(serializers.ModelSerializer):
    started_by_name = serializers.SerializerMethodField()
    task_key = serializers.SerializerMethodField()

    class Meta:
        model = DeployRun
        fields = ['id', 'project', 'task', 'task_key', 'kind', 'branch', 'status', 'commit', 'started_by_name',
                  'created_at', 'ended_at', 'updated_at']
        read_only_fields = fields

    def get_started_by_name(self, run) -> str | None:
        return name_of(run.started_by)

    def get_task_key(self, run) -> str | None:
        return f'{run.project.key}-{run.task_id}' if run.task_id else None


class DeployRunDetailSerializer(DeployRunSerializer):
    class Meta(DeployRunSerializer.Meta):
        fields = DeployRunSerializer.Meta.fields + ['output']
        read_only_fields = fields
