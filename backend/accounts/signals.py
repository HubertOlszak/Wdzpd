from django.db import models
from django.dispatch import Signal


class Change(models.TextChoices):
    BLOCKED = "blocked", "zablokowane"
    UNBLOCKED = "unblocked", "odblokowane"
    ADMIN_GRANTED = "admin_granted", "dostało rolę administratora"
    ADMIN_REVOKED = "admin_revoked", "straciło rolę administratora"


# Decyzja administratora o koncie, wysyłana po zatwierdzeniu transakcji. Odbiorca (np. moduł
# logów) dostaje argumenty `user`, `change` (Change) i `administrator`, czyli kto zdecydował.
user_changed = Signal()

# Usunięcie konta przez użytkownika, wysyłane po zatwierdzeniu transakcji. Odbiorca dostaje
# `user_id` i `anonymised`: True, gdy wiersz konta został jako anonimowy, False, gdy go już nie ma.
account_deleted = Signal()
