import pytest
from django.contrib.gis.measure import D
from django.db import IntegrityError, transaction

from conftest import WROCLAW
from events.models import Event

pytestmark = pytest.mark.django_db


def test_new_event_is_draft(make_event):
    assert make_event().status == Event.Status.DRAFT


def test_event_must_end_after_start(make_event):
    with pytest.raises(IntegrityError), transaction.atomic():
        event = make_event()
        Event.objects.filter(pk=event.pk).update(ends_at=event.starts_at)


def test_capacity_must_be_positive(make_event):
    with pytest.raises(IntegrityError):
        make_event(capacity=0)


def test_search_by_distance(make_event):
    """Legnica jest ok. 62 km od Wrocławia."""
    event = make_event()

    assert list(Event.objects.filter(location__dwithin=(WROCLAW, D(km=70)))) == [event]
    assert not Event.objects.filter(location__dwithin=(WROCLAW, D(km=50))).exists()
