from django.db import models
from django.dispatch import Signal


class Change(models.TextChoices):
    SUBMITTED = "submitted", "złożone"
    WAITLISTED = "waitlisted", "trafiło na listę rezerwową"
    PROMOTED = "promoted", "awansowało z listy rezerwowej"
    APPROVED = "approved", "zatwierdzone przez organizatora"
    REJECTED = "rejected", "odrzucone przez organizatora"
    WITHDRAWN = "withdrawn", "wycofane"


# Zmiana zgłoszenia, wysyłana po zatwierdzeniu transakcji. Odbiorca (np. moduł powiadomień)
# dostaje argumenty `signup` i `change` (Change). Nowe zgłoszenie wysyła SUBMITTED albo WAITLISTED;
# WAITLISTED wychodzi też, gdy oczekujące trafia na listę, bo organizator zatwierdził komplet.
signup_changed = Signal()
