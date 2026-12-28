"""Punktacja akcji dla wolontariusza i powody rekomendacji (założenia, punkt 2.9).

Każde kryterium ocenia akcję od 0 do 1, a ocena razy waga z ustawienia `RECOMMENDATIONS` to jego
punkty. Kryterium, które dało punkty, jest powodem rekomendacji. Wszystko liczy baza, więc lista
ma strony i stałą kolejność.
"""

from django.conf import settings
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.measure import D
from django.db.models import (
    Avg,
    Case,
    F,
    FloatField,
    OuterRef,
    Subquery,
    TextChoices,
    Value,
    When,
)
from django.db.models.functions import Cast, Coalesce
from django.utils import timezone

from events.models import Event
from signups.models import Signup, SignupStatus


class Reason(TextChoices):
    """Kryteria z tekstem dla użytkownika. Kody są też kluczami wag w ustawieniach."""

    INTERESTS = "interests", "pasuje do Twoich zainteresowań"
    NEARBY = "nearby", "blisko Ciebie"
    SKILLS = "skills", "pasuje do Twoich umiejętności"
    KNOWN_ORGANIZATION = "known_organization", "znasz już tę organizację"
    SIMILAR_EVENTS = "similar_events", "podobna do Twoich poprzednich akcji"


def recommend(user):
    """Pasujące akcje od najlepszej. Gdy nie pasuje żadna, np. przy pustym profilu, wszystkie
    dostępne od najbliższego terminu, wtedy bez powodów."""
    events = _available_events(user)
    past = _past_events(user)
    grades = {
        Reason.INTERESTS: _yes_or_no(category__in=user.categories.all()),
        Reason.NEARBY: _nearness(user),
        Reason.SKILLS: _skills_share(user),
        Reason.KNOWN_ORGANIZATION: _yes_or_no(organization__in=past.values("organization")),
        Reason.SIMILAR_EVENTS: _yes_or_no(category__in=past.values("category")),
    }
    weights = settings.RECOMMENDATIONS["WEIGHTS"]
    points = {
        _points_field(reason): grade * Value(float(weights[reason]))
        for reason, grade in grades.items()
    }
    matching = (
        events.annotate(**points)
        .annotate(points=sum(map(F, points), Value(0.0)))
        .filter(points__gt=0)
        # Przy równych punktach wcześniejsza akcja, a potem id, żeby strony się nie mieszały.
        .order_by("-points", "starts_at", "id")
    )
    return matching if matching.exists() else events


def reasons_for(event):
    """Powody rekomendacji akcji z `recommend`, od tego, który dał najwięcej punktów."""
    points = {reason: getattr(event, _points_field(reason), 0) for reason in Reason}
    return sorted((reason for reason in Reason if points[reason] > 0), key=lambda r: -points[r])


def _points_field(reason):
    return f"{reason.value}_points"


def _available_events(user):
    """Akcje, na które użytkownik może się jeszcze zapisać i nie trafi na listę rezerwową."""
    signed_up = Signup.objects.active().filter(volunteer=user).values("event")
    return (
        Event.objects.current()
        .filter(starts_at__gt=timezone.now())
        .exclude(pk__in=signed_up)
        .for_display()
        # Dopóki ktoś czeka na liście rezerwowej, nowe zgłoszenie staje za nim mimo wolnych miejsc.
        .filter(free_places__gt=0, waitlist_count=0)
    )


def _past_events(user):
    """Zakończone akcje, na które użytkownik miał zatwierdzone zgłoszenie."""
    approved = Signup.objects.filter(volunteer=user, status=SignupStatus.APPROVED)
    return Event.objects.filter(
        pk__in=approved.values("event"), ends_at__lte=timezone.now()
    ).exclude(status=Event.Status.CANCELLED)


def _yes_or_no(**condition):
    return Case(When(**condition, then=1.0), default=0.0, output_field=FloatField())


def _nearness(user):
    """W środku obszaru 1, na jego granicy 0,5, poza nim 0.

    Gdy brakuje któregoś z punktów, odległości nie da się policzyć i porównujemy miejscowość.
    """
    if user.location is None or not user.location_consent:
        return _yes_or_no(city__iexact=user.city)
    radius = D(km=user.search_radius_km or settings.RECOMMENDATIONS["DEFAULT_RADIUS_KM"])
    distance = Cast(Distance("location", user.location), FloatField())
    return Case(
        When(location__dwithin=(user.location, radius), then=1.0 - distance / (2 * radius.m)),
        When(location=None, city__iexact=user.city, then=1.0),
        default=0.0,
        output_field=FloatField(),
    )


def _skills_share(user):
    """Jaką część wymaganych umiejętności ma użytkownik; 0, gdy akcja żadnych nie wymaga."""
    required = Event.required_skills.through.objects.filter(event=OuterRef("pk"))
    share = required.values("event").annotate(
        share=Avg(_yes_or_no(skill__in=user.skills.all())),
    )
    return Coalesce(Subquery(share.values("share")), 0.0, output_field=FloatField())
