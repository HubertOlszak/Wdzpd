# Bez tego importu zadania z `shared_task` nie znałyby ustawień Celery w procesie Django.
from .celery import app as celery_app

__all__ = ["celery_app"]
