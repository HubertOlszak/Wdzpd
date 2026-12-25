"""Aplikacja Celery: zadania w tle i harmonogram (ADR-007)."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("wdzpd")
app.config_from_object("django.conf:settings", namespace="CELERY")
# Zadania są w pliku tasks.py każdego modułu z INSTALLED_APPS.
app.autodiscover_tasks()
