from celery import shared_task


@shared_task
def tick():
    """Every minute: sessions whose process vanished are marked failed; queued ones start when slots and memory allow."""
    from . import runner
    runner.reap()
    runner.start_queued()
