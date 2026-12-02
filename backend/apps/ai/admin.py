from django.contrib import admin

from .models import AgentRun, AIAccess, AISettings, ProjectAgent


@admin.register(AIAccess)
class AIAccessAdmin(admin.ModelAdmin):
    list_display = ['user', 'chat', 'agent', 'updated_at']


@admin.register(ProjectAgent)
class ProjectAgentAdmin(admin.ModelAdmin):
    list_display = ['project', 'enabled', 'repo_path', 'permission_mode', 'auto_start']


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ['id', 'project', 'task', 'status', 'triggered_by', 'created_at']
    list_filter = ['status']


admin.site.register(AISettings)
