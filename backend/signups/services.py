"""Reguły zapisów: miejsce albo lista rezerwowa, decyzje organizatora, wycofanie i awans.

    zapis -> oczekujące -> zatwierdzone (organizator)
                        -> na liście rezerwowej (organizator zatwierdził komplet)
          -> na liście rezerwowej -> oczekujące (awans, gdy zwolni się miejsce)
    oczekujące, zatwierdzone albo na liście rezerwowej -> odrzucone (organizator)
                                                       -> wycofane (wolontariusz)

Limit miejsc liczy się względem zgłoszeń zatwierdzonych (założenia, punkt 2.6), więc oczekujących
może być więcej niż miejsc: wybiera organizator. Awansowany też czeka na jego decyzję.

Zgłoszenia zmieniamy tylko z zablokowanym wierszem ich akcji (`select_for_update`). Równoczesne
zapisy, decyzje, wycofania i zmiany limitu czekają więc na siebie: zatwierdzonych nigdy nie jest
więcej niż miejsc, a kolejność się nie miesza. Kto blokuje też konto, robi to przed akcją.
"""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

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


def _lock_event(event_id):
    """Blokuje wiersz akcji do końca transakcji."""
    event = Event.objects.select_for_update().get(pk=event_id)
    if event.status == Event.Status.CANCELLED:
        raise Conflict("Akcja jest anulowana.")
    return event


def _lock_open_event(event_id):
    """Jak `_lock_event`, ale tylko dopóki trwają zapisy na akcję."""
    event = _lock_event(event_id)
    if not event.signups_open:
        raise Conflict("Akcja już się rozpoczęła. Zapisy i wycofania są możliwe tylko wcześniej.")
    return event


def _lock_volunteer(volunteer):
    """Blokuje konto, żeby zapis nie minął się z jego usunięciem i nie zajął miejsca nikomu."""
    accounts = get_user_model().objects.select_for_update().filter(is_active=True)
    if not accounts.filter(pk=volunteer.pk).first():
        raise Conflict("Konto jest usunięte albo zablokowane.")


@transaction.atomic
def sign_up(volunteer, event, accept_collisions=False):
    _lock_volunteer(volunteer)
    event = _lock_open_event(event.pk)
    if event.signups.active().filter(volunteer=volunteer).exists():
        raise Conflict("Masz już zgłoszenie na tę akcję.")
    if not accept_collisions:
        _check_collisions(volunteer, event)

    # Dopóki ktoś czeka na liście rezerwowej, nowe zgłoszenie idzie na jej koniec, nawet jeśli
    # miejsce właśnie się zwolniło. Inaczej wyprzedziłoby czekających.
    waits = _is_full(event) or event.signups.waitlist().exists()
    signup = Signup.objects.create(
        event=event, volunteer=volunteer, status=Status.WAITLISTED if waits else Status.PENDING
    )
    _announce(signup, Change.WAITLISTED if waits else Change.SUBMITTED)
    return signup


def _is_full(event):
    return event.signups.filter(status=Status.APPROVED).count() >= event.capacity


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
    _move(signup, Status.WITHDRAWN, Change.WITHDRAWN)
    refresh_waitlist(event)


@transaction.atomic
def withdraw_all(volunteer):
    """Wycofuje zgłoszenia na nierozpoczęte akcje, gdy wolontariusz usuwa konto."""
    active = Signup.objects.active().filter(volunteer=volunteer)
    # Stała kolejność, żeby dwa równoczesne wywołania nie czekały na siebie nawzajem.
    events = Event.objects.select_for_update().order_by("pk")
    for event in events.filter(
        pk__in=active.values("event"),
        status=Event.Status.PUBLISHED,
        starts_at__gt=timezone.now(),
    ):
        for signup in active.filter(event=event):
            _move(signup, Status.WITHDRAWN, Change.WITHDRAWN)
        refresh_waitlist(event)


@transaction.atomic
def approve(signup, comment=""):
    event = _lock_for_decision(signup)
    if signup.status == Status.APPROVED:
        raise Conflict("To zgłoszenie jest już zatwierdzone.")
    # Po rozpoczęciu nikt już nie awansuje, więc wolne miejsce może dostać każdy z listy.
    if signup.status == Status.WAITLISTED and event.signups_open:
        raise Conflict("To zgłoszenie jest na liście rezerwowej. Awansuje, gdy zwolni się miejsce.")
    if _is_full(event):
        raise Conflict("Wszystkie miejsca są już zajęte.")
    _move(signup, Status.APPROVED, Change.APPROVED, comment=comment, decided_at=timezone.now())
    refresh_waitlist(event)


@transaction.atomic
def reject(signup, comment=""):
    event = _lock_for_decision(signup)
    _move(signup, Status.REJECTED, Change.REJECTED, comment=comment, decided_at=timezone.now())
    refresh_waitlist(event)


def _lock_for_decision(signup):
    """Organizator decyduje do końca akcji, bo ktoś może przyjść, zanim zdąży go zatwierdzić."""
    event = _lock_event(signup.event_id)
    if event.is_over:
        raise Conflict("Akcja już się zakończyła.")
    signup.refresh_from_db(fields=["status"])
    if not signup.is_active:
        raise Conflict("To zgłoszenie jest już wycofane albo odrzucone.")
    return event


def _move(signup, status, change, **fields):
    fields["status"] = status
    for name, value in fields.items():
        setattr(signup, name, value)
    signup.save(update_fields=fields)
    _announce(signup, change)


def refresh_waitlist(event):
    """Dopasowuje listę rezerwową do wolnych miejsc.

    Wywołać z zablokowanym wierszem akcji po każdej zmianie limitu albo liczby zatwierdzonych
    i oczekujących. Po komplecie oczekujący przechodzą na listę rezerwową, w kolejności zapisu.
    Gdy są wolne miejsca, awansują pierwsi z listy. Miejsce, o które ktoś już czeka na decyzję
    organizatora, nie jest wolne. Po rozpoczęciu akcji lista się nie zmienia.
    """
    if not event.signups_open:
        return
    if _is_full(event):
        for signup in event.signups.filter(status=Status.PENDING):
            _move(signup, Status.WAITLISTED, Change.WAITLISTED)
        return
    taken = event.signups.filter(status__in=[Status.PENDING, Status.APPROVED]).count()
    for signup in event.signups.waitlist()[: max(event.capacity - taken, 0)]:
        _move(signup, Status.PENDING, Change.PROMOTED)
