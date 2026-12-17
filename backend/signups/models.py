from django.conf import settings
from django.db import models
from django.db.models import Q


class SignupStatus(models.TextChoices):
    PENDING = "pending", "oczekujące"
    APPROVED = "approved", "zatwierdzone"
    WAITLISTED = "waitlisted", "na liście rezerwowej"
    REJECTED = "rejected", "odrzucone"
    WITHDRAWN = "withdrawn", "wycofane"


# Zajmują wolontariusza na akcji; po wycofaniu albo odrzuceniu można zapisać się ponownie.
ACTIVE_STATUSES = [SignupStatus.PENDING, SignupStatus.APPROVED, SignupStatus.WAITLISTED]


class Signup(models.Model):
    """Zgłoszenie wolontariusza na akcję.

    Kolejność listy rezerwowej wyznacza `created_at`. Reguły zapisu, limitu i awansu
    są w logice zapisów (issue #18), bo zależą od rozstrzygnięć z event stormingu.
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

    class Meta:
        ordering = ["created_at"]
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
