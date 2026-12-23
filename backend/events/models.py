from django.contrib.gis.db import models
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from organizations.models import Membership, Organization
from signups.models import Signup, SignupStatus


def _signup_count(status):
    # Podzapytanie zamiast złączenia z GROUP BY, które wyklucza select_for_update.
    signups = Signup.objects.filter(event=OuterRef("pk"), status=status).order_by()
    return Coalesce(
        Subquery(signups.values("event").annotate(number=Count("pk")).values("number")), 0
    )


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

    def for_display(self):
        """Z danymi do EventSerializer, żeby lista nie pytała bazy o każdą akcję osobno."""
        return (
            self.select_related("organization", "category")
            .prefetch_related("required_skills")
            .annotate(
                free_places=F("capacity") - _signup_count(SignupStatus.APPROVED),
                waitlist_count=_signup_count(SignupStatus.WAITLISTED),
            )
        )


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

    @property
    def signups_open(self):
        """Zapisać się i wycofać można do rozpoczęcia akcji."""
        return self.status == self.Status.PUBLISHED and self.starts_at > timezone.now()

    @property
    def is_over(self):
        """Po terminie, nawet jeśli `finish_ended` jeszcze nie zmieniło statusu."""
        return self.status == self.Status.FINISHED or (
            self.status == self.Status.PUBLISHED and self.ends_at <= timezone.now()
        )
