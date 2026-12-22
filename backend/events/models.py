from django.contrib.gis.db import models
from django.db.models import F, Q
from django.utils import timezone

from organizations.models import Membership, Organization


class EventQuerySet(models.QuerySet):
    def public(self):
        """Akcje widoczne dla wszystkich: poza szkicami i akcjami ukrytych organizacji.

        Blokada organizacji ukrywa jej akcje, a odblokowanie je przywraca.
        """
        return self.exclude(status=Event.Status.DRAFT).filter(
            organization__in=Organization.objects.public()
        )

    def current(self):
        """Opublikowane akcje, które się jeszcze nie skończyły."""
        return self.public().filter(status=Event.Status.PUBLISHED, ends_at__gt=timezone.now())

    def visible_to(self, user):
        """Publiczne i akcje własnych organizacji; administrator widzi wszystkie."""
        if user.is_staff:
            return self.all()
        own = Membership.objects.filter(user=user.pk).values("organization")
        return self.public() | self.filter(organization__in=own)


class Event(models.Model):
    """Akcja wolontariacka organizacji, z terminem, miejscem i limitem uczestników.

    Status zmieniają tylko funkcje z `services.py`, bo pilnują przejść i wysyłają zdarzenie.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "szkic"
        PUBLISHED = "published", "opublikowana"
        FINISHED = "finished", "zakończona"
        CANCELLED = "cancelled", "anulowana"

    organization = models.ForeignKey(
        "organizations.Organization",
        verbose_name="organizacja",
        on_delete=models.PROTECT,
        related_name="events",
    )
    title = models.CharField("nazwa", max_length=200)
    description = models.TextField("opis")
    category = models.ForeignKey(
        "dictionaries.Category",
        verbose_name="rodzaj wolontariatu",
        on_delete=models.PROTECT,
        related_name="events",
    )
    required_skills = models.ManyToManyField(
        "dictionaries.Skill",
        verbose_name="wymagane umiejętności",
        related_name="events",
        blank=True,
    )
    address = models.CharField("adres", max_length=255)
    city = models.CharField("miejscowość", max_length=100)
    # Puste do czasu geokodowania adresu (ADR-006).
    location = models.PointField("współrzędne", geography=True, null=True, blank=True)
    starts_at = models.DateTimeField("początek")
    ends_at = models.DateTimeField("koniec")
    capacity = models.PositiveIntegerField("limit uczestników")
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField("utworzona", auto_now_add=True)
    updated_at = models.DateTimeField("zmieniona", auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        # Id ustala kolejność akcji z tym samym początkiem, żeby nie skakały między stronami listy.
        ordering = ["starts_at", "id"]
        verbose_name = "akcja"
        verbose_name_plural = "akcje"
        indexes = [models.Index(fields=["status", "starts_at"], name="event_status_start_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="event_ends_after_start"
            ),
            models.CheckConstraint(condition=Q(capacity__gte=1), name="event_capacity_positive"),
        ]

    def __str__(self):
        return self.title
