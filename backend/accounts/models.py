from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.gis.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Adres e-mail jest wymagany.")
        user = self.model(email=email.strip().lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not (extra_fields["is_staff"] and extra_fields["is_superuser"]):
            raise ValueError("Superużytkownik musi mieć is_staff i is_superuser.")
        user = self._create_user(email, password, **extra_fields)
        # Konto zakładane z konsoli (createsuperuser) nie dostaje linku aktywacyjnego,
        # więc jego adres od razu uznajemy za potwierdzony; inaczej nie zalogowałoby się przez API.
        from allauth.account.models import EmailAddress

        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        return user


class User(AbstractUser):
    """Konto użytkownika z profilem wolontariusza.

    Logowanie adresem e-mail. Administrator to `is_staff`, a zablokowane konto ma
    `is_active = False`. Kont z historią nie usuwamy, tylko je anonimizujemy, dlatego
    zgłoszenia trzymają się konta przez PROTECT (gorący punkt 9 z event stormingu).
    Zanonimizowane konto ma `deleted_at` i na zawsze zostaje nieaktywne.
    """

    username = None
    email = models.EmailField("adres e-mail", unique=True)

    city = models.CharField("miejscowość", max_length=100, blank=True)
    location = models.PointField(
        "środek obszaru zainteresowania", geography=True, null=True, blank=True
    )
    search_radius_km = models.PositiveSmallIntegerField(
        "promień obszaru zainteresowania (km)", null=True, blank=True
    )
    skills = models.ManyToManyField(
        "dictionaries.Skill", verbose_name="umiejętności", related_name="users", blank=True
    )
    categories = models.ManyToManyField(
        "dictionaries.Category",
        verbose_name="interesujące rodzaje wolontariatu",
        related_name="users",
        blank=True,
    )
    terms_accepted_at = models.DateTimeField("akceptacja regulaminu", null=True, blank=True)
    location_consent = models.BooleanField("zgoda na użycie lokalizacji", default=False)
    deleted_at = models.DateTimeField("usunięte (anonimowe)", null=True, blank=True, editable=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta(AbstractUser.Meta):
        swappable = "AUTH_USER_MODEL"

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        self.email = self.email.strip().lower()
        # Bez zgody nie przechowujemy punktu, także gdy wycofuje ją administrator w panelu.
        if not self.location_consent:
            self.location = None
