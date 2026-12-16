from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Konto użytkownika.

    Na razie bez własnych pól, ale od pierwszej migracji: podmiana modelu użytkownika
    w działającej bazie jest w Django bardzo trudna. Pola dochodzą z modelem danych (issue #12).
    """
