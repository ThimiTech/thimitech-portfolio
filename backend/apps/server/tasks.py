from celery import shared_task


@shared_task
def sample():
    from . import services
    services.sample()


@shared_task
def ingest_traffic():
    from . import traffic
    traffic.ingest(alert=True)


@shared_task
def scan_disk(user_id=None):
    from django.contrib.auth import get_user_model
    from . import services
    services.scan_disk(get_user_model().objects.filter(pk=user_id).first() if user_id else None)
