"""Reguły kont: hasło, usunięcie konta oraz decyzje administratora, czyli blokada i rola.

Administrator nie zmienia własnego konta, więc zawsze zostaje co najmniej jeden. Każda decyzja
blokuje do końca transakcji wiersze obu kont, dlatego dwóch administratorów nie odbierze sobie
roli nawzajem w tej samej chwili. Po zapisie wychodzi zdarzenie `user_changed`.
"""

from uuid import uuid4

from django.contrib.admin.models import LogEntry
from django.db import transaction
from django.db.models import CASCADE, ProtectedError, Value
from django.db.models.functions import Replace
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from core.exceptions import Conflict
from core.signals import send_after_commit
from organizations import services as organizations
from signups import services as signups

from .models import User
from .signals import Change, account_deleted, user_changed

DELETED_NAME = "Konto usunięte"


def _lock(administrator, user):
    if user.pk == administrator.pk:
        raise Conflict("Nie możesz zmienić blokady ani roli własnego konta.")
    # Stała kolejność, żeby dwie równoczesne decyzje nie czekały na siebie nawzajem.
    accounts = User.objects.select_for_update().order_by("pk")
    locked = {
        account.pk: account for account in accounts.filter(pk__in=[administrator.pk, user.pk])
    }
    administrator, user = locked[administrator.pk], locked[user.pk]
    # Ktoś mógł zablokować administratora albo odebrać mu rolę już po sprawdzeniu uprawnień.
    if not (administrator.is_active and administrator.is_staff):
        raise PermissionDenied("Nie masz już uprawnień administratora.")
    if user.deleted_at:
        raise Conflict("To konto zostało usunięte.")
    if user.is_superuser:
        raise Conflict("Konta superużytkownika nie można zmienić przez API.")
    return user


def _save(user, change, administrator):
    user.save(update_fields=["is_active", "is_staff"])
    send_after_commit(
        user_changed, sender=User, user=user, change=change, administrator=administrator
    )
    return user


def _revoke_refresh_tokens(user):
    tokens = OutstandingToken.objects.filter(user=user, blacklistedtoken=None)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in tokens], ignore_conflicts=True
    )


@transaction.atomic
def set_password(user, password):
    """Zapisuje nowe hasło i kończy wszystkie sesje konta; `None` wyłącza logowanie hasłem.

    Access tokeny i tokeny wydane równocześnie ze zmianą odrzuca `CHECK_REVOKE_TOKEN`.
    """
    user.set_password(password)
    # Tylko hasło, żeby zapis nie cofnął równoczesnej blokady konta ani zmiany roli.
    user.save(update_fields=["password"])
    _revoke_refresh_tokens(user)


@transaction.atomic
def delete_account(user):
    """Usuwa konto na żądanie jego właściciela, a konto z historią anonimizuje.

    O tym, co jest historią, decyduje model: wiersze z PROTECT zatrzymują konto (zgłoszenia),
    a te z CASCADE znikają w obu przypadkach.
    """
    # Blokady zawsze w tej kolejności: konto, organizacje, akcje.
    user = User.objects.select_for_update().filter(pk=user.pk, is_active=True).first()
    if not user:
        raise Conflict("Konto jest już usunięte albo zablokowane.")
    if user.is_staff or user.is_superuser:
        raise Conflict(
            "Konta administratora nie można usunąć. Najpierw inny administrator musi odebrać rolę."
        )
    organizations.leave_all(user)
    signups.withdraw_all(user)
    # Przed usunięciem, bo potem tokeny nie są już powiązane z kontem.
    _revoke_refresh_tokens(user)
    _erase_from_admin_log(user.email)

    user_id, anonymised = user.pk, False
    try:
        user.delete()
    except ProtectedError:
        _anonymise(user)
        anonymised = True
    send_after_commit(account_deleted, sender=User, user_id=user_id, anonymised=anonymised)


def _anonymise(user):
    for relation in User._meta.related_objects:
        if relation.on_delete is CASCADE:
            relation.related_model._default_manager.filter(**{relation.field.name: user}).delete()
    for field in User._meta.many_to_many:
        getattr(user, field.name).clear()
    # Komentarz organizatora mógł zawierać dane wolontariusza.
    user.signups.update(comment="")
    # Czysty wiersz pod tym samym id: każde pole, także dodane w przyszłości, wraca do wartości
    # domyślnej. Losowego adresu nikt nie zajmie, a w domenie .invalid nikt nie odbierze poczty.
    anonymous = User(
        pk=user.pk,
        email=f"usuniete-{uuid4().hex}@konto.invalid",
        first_name=DELETED_NAME,
        date_joined=user.date_joined,
        is_active=False,
        deleted_at=timezone.now(),
    )
    anonymous.set_unusable_password()
    anonymous.save(force_update=True)


def _erase_from_admin_log(email):
    """Dziennik panelu admina zapisuje adres przy zmianach konta i przy dodaniu organizatora."""
    LogEntry.objects.filter(object_repr=email).update(object_repr=DELETED_NAME)
    organizer, erased = f'"{email} w ', f'"{DELETED_NAME} w '
    LogEntry.objects.filter(change_message__contains=organizer).update(
        change_message=Replace("change_message", Value(organizer), Value(erased))
    )


@transaction.atomic
def block(administrator, user):
    """Odcina dostęp od razu, także z ważnym access tokenem: każde żądanie sprawdza `is_active`."""
    user = _lock(administrator, user)
    if not user.is_active:
        raise Conflict("Konto jest już zablokowane.")
    user.is_active = False
    _revoke_refresh_tokens(user)
    return _save(user, Change.BLOCKED, administrator)


@transaction.atomic
def unblock(administrator, user):
    user = _lock(administrator, user)
    if user.is_active:
        raise Conflict("Konto nie jest zablokowane.")
    user.is_active = True
    # Logowanie albo odświeżenie równoczesne z blokadą mogło wydać token już po unieważnieniu.
    _revoke_refresh_tokens(user)
    return _save(user, Change.UNBLOCKED, administrator)


@transaction.atomic
def grant_admin(administrator, user):
    user = _lock(administrator, user)
    if user.is_staff:
        raise Conflict("To konto ma już rolę administratora.")
    user.is_staff = True
    return _save(user, Change.ADMIN_GRANTED, administrator)


@transaction.atomic
def revoke_admin(administrator, user):
    user = _lock(administrator, user)
    if not user.is_staff:
        raise Conflict("To konto nie ma roli administratora.")
    user.is_staff = False
    return _save(user, Change.ADMIN_REVOKED, administrator)
