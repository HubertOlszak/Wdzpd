from celery import shared_task

from .services import finish_ended


@shared_task
def finish_ended_events():
    """Kończy akcje po terminie. Harmonogram: `CELERY_BEAT_SCHEDULE` w ustawieniach."""
    return finish_ended()
