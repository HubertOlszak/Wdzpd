"""Reguły zmian akcji: dozwolone przejścia statusów, edycja i zdarzenie `event_changed`.

    szkic -> opublikowana -> zakończona (po terminie)
                          -> anulowana

Szkic można usunąć, opublikowaną akcję tylko anulować. Funkcje dostają akcję z wierszem
zablokowanym przez `select_for_update`, więc równoczesne zmiany się nie nadpisują.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from core.exceptions import Conflict
from core.signals import send_after_commit
from signups import services as signups
from signups.models import SignupStatus

from .models import Event
from .signals import Change, event_changed

# O zmianie tych pól system powiadamia zapisanych (założenia, punkt 2.4).
ANNOUNCED_FIELDS = ["starts_at", "ends_at", "address", "city", "location"]


def _announce(event, change, previous=None):
    send_after_commit(
        event_changed, sender=Event, event=event, change=change, previous=previous or {}
    )


def _set_status(event, status, change):
    event.status = status
    event.save(update_fields=["status", "updated_at"])
    _announce(event, change)


def _check_not_closed(event):
    """Po terminie akcja jest zamknięta, nawet jeśli `finish_ended` jeszcze jej nie zakończyło."""
    if event.status == Event.Status.CANCELLED:
        raise Conflict("Akcja jest anulowana.")
    if event.status == Event.Status.FINISHED or (
        event.status == Event.Status.PUBLISHED and event.ends_at <= timezone.now()
    ):
        raise Conflict("Akcja już się zakończyła.")


def publish(event):
    if event.status != Event.Status.DRAFT:
        raise Conflict("Opublikować można tylko szkic.")
    if not event.organization.can_publish:
        raise Conflict("Akcje publikuje tylko zatwierdzona i niezablokowana organizacja.")
    if event.starts_at <= timezone.now():
        raise Conflict("Termin akcji już minął. Przed publikacją ustaw nowy.")
    _set_status(event, Event.Status.PUBLISHED, Change.PUBLISHED)


def cancel(event):
    _check_not_closed(event)
    if event.status == Event.Status.DRAFT:
        raise Conflict("Szkicu się nie anuluje, można go usunąć.")
    _set_status(event, Event.Status.CANCELLED, Change.CANCELLED)


def delete(event):
    if event.status != Event.Status.DRAFT:
        raise Conflict("Usunąć można tylko szkic. Opublikowaną akcję można anulować.")
    event.delete()


def update(event, data):
    """Zapisuje pola sprawdzone już przez serializer."""
    _check_not_closed(event)
    data = dict(data)
    skills = data.pop("required_skills", None)
    changes = {field: value for field, value in data.items() if getattr(event, field) != value}
    if "capacity" in changes:
        _check_capacity(event, changes["capacity"])
    if changes.keys() & {"address", "city"} and "location" not in data:
        # Stary punkt pokazywałby na mapie poprzednie miejsce; nowy ustali geokodowanie (#52).
        changes["location"] = None

    # Pierwsze ustawienie punktu na mapie nie jest zmianą miejsca, dlatego pomijamy None.
    previous = {
        field: getattr(event, field)
        for field in ANNOUNCED_FIELDS
        if field in changes and getattr(event, field) is not None
    }
    for field, value in changes.items():
        setattr(event, field, value)
    event.save()
    if skills is not None:
        event.required_skills.set(skills)
    # Wyższy limit zwalnia miejsca, a nowy termin może ponownie otworzyć zapisy.
    signups.promote_waitlisted(event)
    if previous and event.status == Event.Status.PUBLISHED:
        _announce(event, Change.UPDATED, previous)


def _check_capacity(event, capacity):
    approved = event.signups.filter(status=SignupStatus.APPROVED).count()
    if capacity < approved:
        raise ValidationError(
            {"capacity": [f"Limit nie może być niższy niż liczba zatwierdzonych ({approved})."]}
        )


@transaction.atomic
def finish_ended():
    """Kończy opublikowane akcje po terminie i zwraca ich liczbę. Uruchamiać cyklicznie (#14)."""
    # Akcję, którą ktoś właśnie zmienia, pominie; zakończy ją następne uruchomienie.
    events = Event.objects.select_for_update(skip_locked=True).filter(
        status=Event.Status.PUBLISHED, ends_at__lte=timezone.now()
    )
    for event in events:
        _set_status(event, Event.Status.FINISHED, Change.FINISHED)
    return len(events)
