from functools import partial

from django.db import transaction


def send_after_commit(signal, **kwargs):
    """Wysyła sygnał po zatwierdzeniu transakcji. Błąd odbiorcy trafia tylko do logów."""
    transaction.on_commit(partial(signal.send_robust, **kwargs))
