import pytest

from events.models import Event
from signups.models import Signup
from signups.signals import signup_changed

Status = Signup.Status


@pytest.fixture
def people(django_user_model):
    return [django_user_model.objects.create_user(f"osoba{n}@example.com") for n in range(5)]


@pytest.fixture
def event(make_event):
    return make_event(status=Event.Status.PUBLISHED, capacity=2)


@pytest.fixture
def full(event, people):
    """Akcja z dwoma zatwierdzonymi na dwa miejsca i dwiema osobami na liście rezerwowej."""

    def add(person, status):
        return Signup.objects.create(event=event, volunteer=person, status=status)

    approved = [add(person, Status.APPROVED) for person in people[:2]]
    waiting = [add(person, Status.WAITLISTED) for person in people[2:4]]
    return event, approved, waiting


@pytest.fixture
def received():
    changes = []

    def receiver(sender, signup, change, **kwargs):
        changes.append((signup.volunteer, change))

    signup_changed.connect(receiver)
    yield changes
    signup_changed.disconnect(receiver)
