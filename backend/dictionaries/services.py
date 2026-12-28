from core.exceptions import Conflict


def delete(entry):
    """Usuwa pozycję, której nikt nie używa. Funkcja dostaje ją z wierszem zablokowanym przez
    `select_for_update`, więc nikt nie zacznie jej używać między sprawdzeniem a usunięciem."""
    events, users = entry.events.count(), entry.users.count()
    if events or users:
        raise Conflict(
            f"Pozycja jest używana (akcje: {events}, profile: {users}), więc nie można jej "
            "usunąć. Można zmienić jej nazwę."
        )
    entry.delete()
