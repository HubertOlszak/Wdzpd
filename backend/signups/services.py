"""Reguły zapisów: miejsce albo lista rezerwowa, wycofanie i awans.

    zapis -> oczekujące
          -> na liście rezerwowej -> oczekujące (awans, gdy zwolni się miejsce)
    oczekujące, zatwierdzone albo na liście rezerwowej -> wycofane

Limit miejsc liczy się względem zgłoszeń zatwierdzonych (założenia, punkt 2.6), więc oczekujących
może być więcej niż miejsc: wybiera organizator. Awansowany też czeka na jego decyzję.

Zgłoszenia zmieniamy tylko z zablokowanym wierszem ich akcji (`select_for_update`). Równoczesne
zapisy, wycofania i zmiany limitu czekają więc na siebie, a kolejność się nie miesza.
"""

from django.db import transaction

from core.exceptions import Conflict
from core.signals import send_after_commit
from events.models import Event

from .models import Signup
from .signals import Change, signup_changed

Status = Signup.Status


class Collision(Conflict):
    """Wolontariusz ma już zgłoszenia na akcje (`events`) w tym samym czasie."""

    default_detail = "W tym czasie masz już inną akcję."

    def __init__(self, events):
        super().__init__()
        self.events = events


def _announce(signup, change):
    send_after_commit(signup_changed, sender=Signup, signup=signup, change=change)


def _lock_open_event(event_id):
    """Blokuje wiersz akcji do końca transakcji, o ile zapisy na nią trwają."""
    event = Event.objects.select_for_update().get(pk=event_id)
    if event.status == Event.Status.CANCELLED:
        raise Conflict("Akcja jest anulowana.")
    if not event.signups_open:
        raise Conflict("Akcja już się rozpoczęła. Zapisy i wycofania są możliwe tylko wcześniej.")
    return event


@transaction.atomic
def sign_up(volunteer, event, accept_collisions=False):
    event = _lock_open_event(event.pk)
    if event.signups.active().filter(volunteer=volunteer).exists():
        raise Conflict("Masz już zgłoszenie na tę akcję.")
    if not accept_collisions:
        _check_collisions(volunteer, event)

    # Dopóki ktoś czeka na liście rezerwowej, nowe zgłoszenie idzie na jej koniec, nawet jeśli
    # miejsce właśnie się zwolniło. Inaczej wyprzedziłoby czekających.
    approved = event.signups.filter(status=Status.APPROVED).count()
    waits = approved >= event.capacity or event.signups.waitlist().exists()
    signup = Signup.objects.create(
        event=event, volunteer=volunteer, status=Status.WAITLISTED if waits else Status.PENDING
    )
    _announce(signup, Change.WAITLISTED if waits else Change.SUBMITTED)
    return signup


def _check_collisions(volunteer, event):
    active = Signup.objects.active().filter(volunteer=volunteer).values("event")
    events = Event.objects.select_related("organization").filter(
        pk__in=active,
        status=Event.Status.PUBLISHED,
        starts_at__lt=event.ends_at,
        ends_at__gt=event.starts_at,
    )
    if events:
        raise Collision(events)


@transaction.atomic
def withdraw(signup):
    event = _lock_open_event(signup.event_id)
    # Dopiero pod blokadą status jest pewny: zgłoszenie mogło w międzyczasie awansować.
    signup.refresh_from_db(fields=["status"])
    if not signup.is_active:
        raise Conflict("To zgłoszenie jest już wycofane albo odrzucone.")
    signup.status = Status.WITHDRAWN
    signup.save(update_fields=["status"])
    _announce(signup, Change.WITHDRAWN)
    promote_waitlisted(event)


def promote_waitlisted(event):
    """Awansuje pierwszych z listy rezerwowej, tylu, ile jest wolnych miejsc.

    Wywołać po każdym zwolnieniu miejsca, z zablokowanym wierszem akcji. Miejsce, o które ktoś
    już czeka na decyzję organizatora, nie jest wolne, więc liczą się tu też oczekujący.
    """
    if not event.signups_open:
        return
    taken = event.signups.filter(status__in=[Status.PENDING, Status.APPROVED]).count()
    free = max(event.capacity - taken, 0)
    for signup in event.signups.waitlist()[:free]:
        signup.status = Status.PENDING
        signup.save(update_fields=["status"])
        _announce(signup, Change.PROMOTED)
