from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Exists, OuterRef

from .validators import validate_krs, validate_logo_size, validate_nip


class OrganizationQuerySet(models.QuerySet):
    def public(self):
        """Organizacje widoczne dla wszystkich: zatwierdzone i niezablokowane."""
        return self.filter(status=Organization.Status.APPROVED, blocked_at=None)

    def visible_to(self, user):
        """Publiczne i własne; administrator widzi wszystkie."""
        if user.is_staff:
            return self.all()
        # Podzapytanie zamiast złączenia: bez duplikatów i z możliwością select_for_update.
        own = Membership.objects.filter(user=user.pk).values("organization")
        return self.public() | self.filter(pk__in=own)

    def with_only_organizer(self, user):
        """Dodaje `only_organizer`: czy poza `user` nie prowadzi jej nikt z aktywnym kontem."""
        others = Membership.objects.filter(
            organization=OuterRef("pk"), user__is_active=True
        ).exclude(user=user)
        return self.annotate(only_organizer=~Exists(others))


class Organization(models.Model):
    """Organizacja. Akcje publikuje tylko zatwierdzona i niezablokowana.

    Status i blokadę zmieniają tylko funkcje z `services.py`, bo wysyłają zdarzenie o decyzji.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "oczekująca"
        APPROVED = "approved", "zatwierdzona"
        REJECTED = "rejected", "odrzucona"

    name = models.CharField("nazwa", max_length=200)
    description = models.TextField("opis")
    logo = models.ImageField(
        "logo",
        upload_to="organizations/logos/",
        blank=True,
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp"]), validate_logo_size],
    )
    email = models.EmailField("e-mail kontaktowy")
    phone = models.CharField("telefon", max_length=30, blank=True)
    website = models.URLField("strona WWW", blank=True)
    address = models.CharField("adres", max_length=255)
    city = models.CharField("miejscowość", max_length=100)
    nip = models.CharField("NIP", max_length=10, blank=True, validators=[validate_nip])
    krs = models.CharField("KRS", max_length=10, blank=True, validators=[validate_krs])

    status = models.CharField(
        "status", max_length=20, choices=Status.choices, default=Status.PENDING
    )
    rejection_reason = models.TextField("uzasadnienie odrzucenia", blank=True)
    decided_at = models.DateTimeField("data decyzji administratora", null=True, blank=True)
    # Blokada jest osobno od statusu, żeby odblokowanie przywracało poprzedni stan.
    blocked_at = models.DateTimeField("zablokowana od", null=True, blank=True)
    created_at = models.DateTimeField("utworzona", auto_now_add=True)

    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Membership",
        verbose_name="organizatorzy",
        related_name="organizations",
    )

    objects = OrganizationQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name = "organizacja"
        verbose_name_plural = "organizacje"

    def __str__(self):
        return self.name

    @property
    def can_publish(self):
        return self.status == self.Status.APPROVED and self.blocked_at is None


class Membership(models.Model):
    """Organizator działający w imieniu organizacji."""

    organization = models.ForeignKey(
        Organization, verbose_name="organizacja", on_delete=models.CASCADE
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="użytkownik", on_delete=models.CASCADE
    )
    joined_at = models.DateTimeField("dołączył", auto_now_add=True)

    class Meta:
        verbose_name = "organizator"
        verbose_name_plural = "organizatorzy"
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="membership_unique")
        ]

    def __str__(self):
        return f"{self.user} w {self.organization}"
