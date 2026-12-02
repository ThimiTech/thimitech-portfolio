from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import AccessViewSet, ChatViewSet, DeployViewSet, OverviewView, ProjectAgentViewSet, RunViewSet, SettingsView, TaskAIView

router = DefaultRouter()
router.register('chats', ChatViewSet, basename='ai-chat')
router.register('runs', RunViewSet, basename='ai-run')
router.register('projects', ProjectAgentViewSet, basename='ai-project')
router.register('access', AccessViewSet, basename='ai-access')
router.register('deploys', DeployViewSet, basename='ai-deploy')
urlpatterns = [
    path('overview/', OverviewView.as_view()),
    path('settings/', SettingsView.as_view()),
    path('tasks/<int:task_id>/', TaskAIView.as_view()),
] + router.urls
