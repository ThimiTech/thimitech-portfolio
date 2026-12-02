from rest_framework.routers import DefaultRouter

from .views import AccessViewSet, HealthViewSet

router = DefaultRouter()
router.register('access', AccessViewSet, basename='server-access')
router.register('', HealthViewSet, basename='server')
urlpatterns = router.urls
