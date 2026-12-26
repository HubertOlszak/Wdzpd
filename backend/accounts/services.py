"""Reguły kont: hasło oraz decyzje administratora, czyli blokada i rola administratora.

Administrator nie zmienia własnego konta, więc zawsze zostaje co najmniej jeden. Każda decyzja
blokuje do końca transakcji wiersze obu kont, dlatego dwóch administratorów nie odbierze sobie
roli nawzajem w tej samej chwili. Po zapisie wychodzi zdarzenie `user_changed`.
"""

from django.db import transaction
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from core.exceptions import Conflict
from core.signals import send_after_commit

from .models import User
from .signals import Change, user_changed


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
