from django.conf import settings
from django.db import models
from django.db.models import Case, Count, OuterRef, Q, Subquery, When


class SignupStatus(models.TextChoices):
    PENDING = "pending", "oczekujące"
    APPROVED = "approved", "zatwierdzone"
    WAITLISTED = "waitlisted", "na liście rezerwowej"
    REJECTED = "rejected", "odrzucone"
    WITHDRAWN = "withdrawn", "wycofane"


# Zajmują wolontariusza na akcji; po wycofaniu albo odrzuceniu można zapisać się ponownie.
ACTIVE_STATUSES = [SignupStatus.PENDING, SignupStatus.APPROVED, SignupStatus.WAITLISTED]


class SignupQuerySet(models.QuerySet):
    def active(self):
        return self.filter(status__in=ACTIVE_STATUSES)

    def waitlist(self):
        """Lista rezerwowa od pierwszego w kolejce."""
        return self.filter(status=SignupStatus.WAITLISTED).order_by("created_at", "id")

    def for_organizer(self):
        """Z danymi do EventSignupSerializer."""
        return (
            self.select_related("volunteer")
            .prefetch_related("volunteer__skills")
            .with_waitlist_position()
        )

    def with_waitlist_position(self):
        """Dodaje `waitlist_position`: miejsce na liście rezerwowej od 1, a poza nią None."""
        not_later = Q(created_at__lt=OuterRef("created_at")) | Q(
            created_at=OuterRef("created_at"), id__lte=OuterRef("id")
        )
        position = (
            Signup.objects.filter(
                not_later, event=OuterRef("event"), status=SignupStatus.WAITLISTED
            )
            .order_by()
            .values("event")
            .annotate(number=Count("pk"))
            .values("number")
        )
        return self.annotate(
            waitlist_position=Case(When(status=SignupStatus.WAITLISTED, then=Subquery(position)))
        )


class Signup(models.Model):
    """Zgłoszenie wolontariusza na akcję.

    Kolejność listy rezerwowej wyznacza `created_at`. Status zmieniają tylko funkcje
    z `services.py`, bo pilnują limitu miejsc, kolejności i wysyłają zdarzenie.
    """

    Status = SignupStatus

    event = models.ForeignKey(
        "events.Event", verbose_name="akcja", on_delete=models.PROTECT, related_name="signups"
    )
    volunteer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="wolontariusz",
        on_delete=models.PROTECT,
        related_name="signups",
    )
    status = models.CharField(
        "status", max_length=20, choices=Status.choices, default=Status.PENDING
    )
    comment = models.TextField("komentarz organizatora", blank=True)
    created_at = models.DateTimeField("złożone", auto_now_add=True)
    decided_at = models.DateTimeField("data decyzji organizatora", null=True, blank=True)

    objects = SignupQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "zgłoszenie"
        verbose_name_plural = "zgłoszenia"
        indexes = [models.Index(fields=["event", "status", "created_at"], name="signup_queue_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "volunteer"],
                condition=Q(status__in=ACTIVE_STATUSES),
                name="signup_one_active_per_event",
            )
        ]

    def __str__(self):
        return f"{self.volunteer} → {self.event}"

    @property
    def is_active(self):
        return self.status in ACTIVE_STATUSES
