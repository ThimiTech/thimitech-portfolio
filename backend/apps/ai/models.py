"""Claude in the workspace, on the server's Claude subscription (the `claude` CLI, never an API key).

Two faces:
- Chat: a floating assistant (Haiku) for people an admin enabled. It reads the platform only through the
  platform's own API *as that person*, so every role, project and clearance rule still applies.
- Agent: a Claude Code session that works a ticket on an AI-enabled project's checkout on this server,
  comments, asks questions and moves the issue across the board as the "Claude" account.
"""
import uuid

from django.conf import settings
from django.db import models

from apps.pm.models import Project, Task


class AIAccess(models.Model):
    """Who may use what. Super admins always may; everyone else only when a super admin turns it on."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_access')
    chat = models.BooleanField(default=False, help_text='Floating assistant in the workspace.')
    agent = models.BooleanField(default=False, help_text='Start and watch Claude sessions on projects they can open.')
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)


class AISettings(models.Model):
    """Singleton (pk=1): models, the bot account and the last subscription usage a session reported."""
    agent_user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    chat_model = models.CharField(max_length=60, default='claude-haiku-5-5')
    agent_model = models.CharField(max_length=60, blank=True, help_text="Default for projects; blank = the plan's default.")
    max_parallel_runs = models.PositiveSmallIntegerField(default=2)
    # Resource caps (apps.ai.isolation), edited in Server health -> AI by people with server access.
    memory_max_mb = models.PositiveIntegerField(default=5120, help_text='All sessions and chats together.')
    run_memory_max_mb = models.PositiveIntegerField(default=2048, help_text='One session or chat, with its builds and tests.')
    cpu_weight = models.PositiveSmallIntegerField(default=20, help_text='CPU/IO share vs. the websites (100 = equal).')
    min_free_mb = models.PositiveIntegerField(default=1024, help_text='New sessions wait while less memory than this is free.')
    max_parallel_chats = models.PositiveSmallIntegerField(default=3)
    rate_limit = models.JSONField(default=dict, blank=True)  # last `rate_limit_event.rate_limit_info` from the CLI
    rate_limit_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ProjectAgent(models.Model):
    """A project's Claude set-up. The server path, permission mode and tools are super-admin only."""
    class Mode(models.TextChoices):
        ACCEPT_EDITS = 'acceptEdits', 'Edit files; run only the allowed commands'
        AUTO = 'auto', 'Auto (a safety classifier approves each action)'

    class Finish(models.TextChoices):
        DONE = 'done', 'Done'
        REVIEW = 'review', 'In review'

    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name='ai_agent')
    enabled = models.BooleanField(default=False)
    repo_path = models.CharField(max_length=500, blank=True, help_text='Absolute path of the checkout on this server.')
    model = models.CharField(max_length=60, blank=True, help_text='Blank = the default agent model.')
    permission_mode = models.CharField(max_length=12, choices=Mode.choices, default=Mode.ACCEPT_EDITS)
    allowed_tools = models.TextField(blank=True, help_text='Extra Claude Code tool rules, one per line, e.g. Bash(npm test *).')
    instructions = models.TextField(blank=True, max_length=20000, help_text='Standing instructions for every session.')
    finish_status = models.CharField(max_length=8, choices=Finish.choices, default=Finish.DONE)
    auto_start = models.BooleanField(default=True, help_text='Start a session when an issue is assigned to Claude.')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)


class ChatConversation(models.Model):
    class Status(models.TextChoices):
        IDLE = 'idle', 'Idle'
        RUNNING = 'running', 'Answering'
        ERROR = 'error', 'Error'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_chats')
    title = models.CharField(max_length=120, blank=True)
    session_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    started = models.BooleanField(default=False)  # the CLI session exists, so later turns --resume it
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.IDLE)
    error = models.CharField(max_length=500, blank=True)
    pid = models.IntegerField(null=True, blank=True)
    stop_requested = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']


class ChatMessage(models.Model):
    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=[('user', 'User'), ('assistant', 'Assistant')])
    text = models.TextField(blank=True)
    tools = models.JSONField(default=list, blank=True)  # tool names the answer used ("search_workspace")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']


class AgentRun(models.Model):
    """One Claude Code session (it may span several resumes: questions answered, follow-up messages)."""
    class Status(models.TextChoices):
        QUEUED = 'queued', 'Queued'
        RUNNING = 'running', 'Running'
        WAITING = 'waiting', 'Waiting for an answer'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        STOPPED = 'stopped', 'Stopped'

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='ai_runs')
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name='ai_runs')
    title = models.CharField(max_length=200)
    prompt = models.TextField(blank=True, max_length=20000)  # free-form sessions; ticket sessions build theirs
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    session_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    started = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    model = models.CharField(max_length=60, blank=True)
    cwd = models.CharField(max_length=500, blank=True)
    pid = models.IntegerField(null=True, blank=True)
    stop_requested = models.BooleanField(default=False)
    question = models.TextField(blank=True)  # open question while WAITING
    task_finished = models.BooleanField(default=False)  # the agent called complete_task
    result = models.TextField(blank=True)
    error = models.TextField(blank=True)
    cost_usd = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True,
                                   help_text='Equivalent API price the CLI reports; billed to the subscription, not charged.')
    turns = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [models.UniqueConstraint(fields=['task'], condition=models.Q(status__in=['queued', 'running']),
                                               name='one_active_ai_run_per_task')]

    @property
    def active(self):
        return self.status in self.ACTIVE


class AgentEvent(models.Model):
    """The session transcript as the UI shows it. `delivered=False` marks a human message still to be sent."""
    class Kind(models.TextChoices):
        PROMPT = 'prompt', 'Prompt'
        MESSAGE = 'message', 'Message from a person'
        TEXT = 'text', 'Claude'
        TOOL = 'tool', 'Tool call'
        TOOL_RESULT = 'tool_result', 'Tool result'
        QUESTION = 'question', 'Question'
        STATUS = 'status', 'Status'
        RESULT = 'result', 'Result'
        ERROR = 'error', 'Error'

    run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=12, choices=Kind.choices)
    text = models.TextField(blank=True)
    data = models.JSONField(default=dict, blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    delivered = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        indexes = [models.Index(fields=['run', 'id'])]


class DeployRun(models.Model):
    """A production operation on an AI-enabled project's server checkout, run through the server-projects skill's
    `proj` CLI (which holds the deploy lock, backs up before migrations, health-checks and writes the journal).
    Super admins start these from the workspace: ship a reviewed branch, redeploy, or restart."""
    class Kind(models.TextChoices):
        SHIP = 'ship', 'Ship a branch'
        DEPLOY = 'deploy', 'Deploy'
        RESTART = 'restart', 'Restart'

    class Status(models.TextChoices):
        QUEUED = 'queued', 'Queued'
        RUNNING = 'running', 'Running'
        SUCCEEDED = 'succeeded', 'Succeeded'
        FAILED = 'failed', 'Failed'

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='deploy_runs')
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name='deploy_runs')
    kind = models.CharField(max_length=8, choices=Kind.choices)
    branch = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    output = models.TextField(blank=True)
    commit = models.CharField(max_length=40, blank=True)  # live checkout HEAD afterwards
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    pid = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [models.UniqueConstraint(fields=['project'], condition=models.Q(status__in=['queued', 'running']),
                                               name='one_active_deploy_per_project')]
