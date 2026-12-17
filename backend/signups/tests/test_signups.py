import pytest
from django.db import IntegrityError, transaction

from signups.models import Signup

pytestmark = pytest.mark.django_db


def test_one_active_signup_per_event(make_event, volunteer):
    event = make_event()
    Signup.objects.create(event=event, volunteer=volunteer)

    with pytest.raises(IntegrityError), transaction.atomic():
        Signup.objects.create(event=event, volunteer=volunteer, status=Signup.Status.WAITLISTED)


@pytest.mark.parametrize("closed", [Signup.Status.WITHDRAWN, Signup.Status.REJECTED])
def test_can_sign_up_again_after_withdrawal_or_rejection(make_event, volunteer, closed):
    event = make_event()
    Signup.objects.create(event=event, volunteer=volunteer, status=closed)

    Signup.objects.create(event=event, volunteer=volunteer)

    assert event.signups.count() == 2


def test_waitlist_keeps_signup_order(make_event, volunteer, django_user_model):
    event = make_event(capacity=1)
    second = django_user_model.objects.create_user("drugi@example.com")
    Signup.objects.create(event=event, volunteer=volunteer, status=Signup.Status.WAITLISTED)
    Signup.objects.create(event=event, volunteer=second, status=Signup.Status.WAITLISTED)

    queue = event.signups.filter(status=Signup.Status.WAITLISTED)

    assert [s.volunteer for s in queue] == [volunteer, second]


def test_volunteer_with_history_cannot_be_deleted(make_event, volunteer):
    """Konta z historią anonimizujemy zamiast usuwać."""
    Signup.objects.create(event=make_event(), volunteer=volunteer)

    with pytest.raises(IntegrityError), transaction.atomic():
        volunteer.delete()
