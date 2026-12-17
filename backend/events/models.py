from django.contrib.gis.db import models
from django.db.models import F, Q


class Event(models.Model):
    """Akcja wolontariacka organizacji, z terminem, miejscem i limitem uczestników."""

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

    class Meta:
        ordering = ["starts_at"]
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
