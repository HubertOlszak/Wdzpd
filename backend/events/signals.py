from django.db import models
from django.dispatch import Signal


class Change(models.TextChoices):
    PUBLISHED = "published", "opublikowana"
    UPDATED = "updated", "zmieniony termin albo miejsce"
    CANCELLED = "cancelled", "anulowana"
    FINISHED = "finished", "zakończona"


# Zmiana akcji ważna dla uczestników, wysyłana po zatwierdzeniu transakcji. Odbiorca (np. moduł
# powiadomień) dostaje argumenty `event`, `change` (Change) i `previous`: przy UPDATED to słownik
# zmienionych pól z poprzednimi wartościami, np. {"starts_at": ...}, a poza tym pusty.
event_changed = Signal()
