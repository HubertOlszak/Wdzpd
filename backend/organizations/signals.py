from django.db import models
from django.dispatch import Signal


class Decision(models.TextChoices):
    APPROVED = "approved", "zatwierdzona"
    REJECTED = "rejected", "odrzucona"
    BLOCKED = "blocked", "zablokowana"
    UNBLOCKED = "unblocked", "odblokowana"


# Decyzja administratora o organizacji, wysyłana po zatwierdzeniu transakcji. Odbiorca (np. moduł
# powiadomień) dostaje argumenty `organization` i `decision` (Decision). Uzasadnienie odrzucenia
# jest w `organization.rejection_reason`.
organization_decided = Signal()
