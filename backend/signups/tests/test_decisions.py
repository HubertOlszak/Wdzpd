"""Zgłoszenia widziane przez organizatora i jego decyzje."""

from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import client_for
from dictionaries.models import Skill
from events.models import Event
from organizations.models import Membership, Organization
from signups import services
from signups.models import Signup
from signups.tests.test_api import EVENTS_URL, URL, in_days, run_while_locked, sign_up, statuses

pytestmark = pytest.mark.django_db

Status = Signup.Status


def event_signups_url(event):
    return f"{EVENTS_URL}{event.pk}/signups/"


def decide(user, signup, decision, **data):
    return client_for(user).post(f"{URL}{signup.pk}/{decision}/", data, format="json")


@pytest.fixture
def pending(event, people):
    """Pięć oczekujących zgłoszeń na dwa miejsca."""
    return [Signup.objects.create(event=event, volunteer=person) for person in people]


@pytest.fixture
def stranger(django_user_model):
    """Organizator innej organizacji."""
    user = django_user_model.objects.create_user("obcy@example.com")
    other = Organization.objects.create(name="Inna", status=Organization.Status.APPROVED)
    Membership.objects.create(organization=other, user=user)
    return user


# Lista zgłoszeń do akcji


def test_organizer_sees_signups_with_volunteers_in_order(full, organizer, volunteer, make_event):
    event, approved, waiting = full
    volunteer.first_name, volunteer.last_name = "Zofia", "Mazur"
    volunteer.save()
    volunteer.skills.add(Skill.objects.create(name="Pierwsza pomoc"))
    last = Signup.objects.create(event=event, volunteer=volunteer, status=Status.WAITLISTED)
    Signup.objects.create(event=make_event(status=Event.Status.PUBLISHED), volunteer=volunteer)

    response = client_for(organizer).get(event_signups_url(event))

    assert response.status_code == 200
    results = response.json()["results"]
    assert [item["id"] for item in results] == [s.pk for s in (*approved, *waiting, last)]
    assert [item["waitlist_position"] for item in results] == [None, None, 1, 2, 3]
    person = results[-1]["volunteer"]
    assert (person["first_name"], person["last_name"]) == ("Zofia", "Mazur")
    assert person["email"] == volunteer.email
    assert [skill["name"] for skill in person["skills"]] == ["Pierwsza pomoc"]
    # Tylko to, co potrzebne do decyzji: bez lokalizacji, zgód i ról.
    assert set(person) == {"id", "first_name", "last_name", "email", "skills"}


def test_event_signups_are_filtered_by_status(full, organizer):
    event, _, waiting = full
    client, url = client_for(organizer), event_signups_url(event)

    results = client.get(url, {"status": "waitlisted"}).json()["results"]

    assert [item["id"] for item in results] == [signup.pk for signup in waiting]
    assert client.get(url, {"status": "nieznany"}).status_code == 400


def test_only_organizer_sees_event_signups(full, organizer, stranger, administrator):
    event, approved, _ = full
    url = event_signups_url(event)

    assert client_for().get(url).status_code == 401
    for user in (approved[0].volunteer, stranger, administrator):
        assert client_for(user).get(url).status_code == 403
    assert client_for(organizer).get(f"{EVENTS_URL}0/signups/").status_code == 404

    Event.objects.update(status=Event.Status.DRAFT)
    assert client_for(stranger).get(url).status_code == 404
    assert client_for(organizer).get(url).status_code == 200


def test_blocked_organization_loses_access_to_volunteers(pending, organizer):
    Organization.objects.update(blocked_at=timezone.now())

    response = client_for(organizer).get(event_signups_url(pending[0].event))

    assert response.status_code == 403
    assert "zablokowana" in response.json()["detail"]


def test_event_signups_do_not_query_per_person(pending, organizer, django_assert_max_num_queries):
    # Akcja z organizacją, członkostwo, liczba zgłoszeń, zgłoszenia z osobami, umiejętności.
    with django_assert_max_num_queries(5):
        client_for(organizer).get(event_signups_url(pending[0].event))


# Zatwierdzenie


def test_organizer_approves_with_comment(pending, organizer):
    response = decide(organizer, pending[0], "approve", comment="Zabierz rękawice")

    assert response.status_code == 200
    data = response.json()
    assert (data["id"], data["status"]) == (pending[0].pk, "approved")
    assert data["volunteer"]["email"] == pending[0].volunteer.email
    mine = client_for(pending[0].volunteer).get(f"{URL}{pending[0].pk}/").json()
    assert (mine["status"], mine["comment"]) == ("approved", "Zabierz rękawice")
    assert mine["decided_at"] is not None
    # Zostało wolne miejsce, więc reszta dalej czeka na decyzję.
    assert statuses(*pending[1:]) == [Status.PENDING] * 4


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_comment_is_optional_and_limited(pending, organizer, decision):
    assert decide(organizer, pending[0], decision, comment="x" * 2001).status_code == 400
    assert statuses(pending[0]) == [Status.PENDING]

    response = client_for(organizer).post(f"{URL}{pending[0].pk}/{decision}/")

    assert response.status_code == 200
    assert response.json()["comment"] == ""


def test_last_approval_moves_rest_to_waitlist_in_signup_order(pending, organizer):
    """Kolejność decyzji nie ma znaczenia: na liście rezerwowej liczy się czas zapisu."""
    decide(organizer, pending[3], "approve")
    decide(organizer, pending[1], "approve")

    results = client_for(organizer).get(event_signups_url(pending[0].event)).json()["results"]

    assert [(item["status"], item["waitlist_position"]) for item in results] == [
        ("waitlisted", 1),
        ("approved", None),
        ("waitlisted", 2),
        ("approved", None),
        ("waitlisted", 3),
    ]


def test_person_moved_to_waitlist_is_ahead_of_later_signups(full, organizer, volunteer):
    """Awansowany nie traci miejsca w kolejce, gdy organizator zatwierdzi kogoś innego."""
    event, approved, waiting = full
    services.withdraw(approved[0])
    late = Signup.objects.create(event=event, volunteer=volunteer)
    assert statuses(*waiting, late) == [Status.PENDING, Status.WAITLISTED, Status.PENDING]

    decide(organizer, late, "approve")

    positions = [
        client_for(signup.volunteer).get(f"{URL}{signup.pk}/").json()["waitlist_position"]
        for signup in waiting
    ]
    assert positions == [1, 2]


def test_waitlist_cannot_be_skipped(full, organizer):
    _, approved, waiting = full

    response = decide(organizer, waiting[1], "approve")

    assert response.status_code == 409
    assert "na liście rezerwowej" in response.json()["detail"]
    assert statuses(*approved, *waiting) == [Status.APPROVED] * 2 + [Status.WAITLISTED] * 2


def test_full_event_accepts_nobody(full, organizer, volunteer):
    """Oczekujący przy komplecie, np. po zmianie limitu w panelu admina."""
    event, _, _ = full
    signup = Signup.objects.create(event=event, volunteer=volunteer)

    response = decide(organizer, signup, "approve")

    assert response.status_code == 409
    assert "zajęte" in response.json()["detail"]
    assert statuses(signup) == [Status.PENDING]


def test_approved_signup_is_not_approved_again(full, organizer):
    _, approved, _ = full

    assert decide(organizer, approved[0], "approve").status_code == 409


# Odrzucenie


def test_rejection_frees_place_for_first_waiting(full, organizer):
    _, approved, waiting = full
    Signup.objects.filter(pk=approved[0].pk).update(comment="Do zobaczenia")

    response = decide(organizer, approved[0], "reject")

    assert response.status_code == 200
    # Komentarz do poprzedniej decyzji znika.
    assert (response.json()["status"], response.json()["comment"]) == ("rejected", "")
    assert response.json()["decided_at"] is not None
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]


def test_rejection_of_promoted_person_promotes_next(full, organizer):
    _, approved, waiting = full
    services.withdraw(approved[0])

    decide(organizer, waiting[0], "reject", comment="Brak uprawnień")

    assert statuses(*waiting) == [Status.REJECTED, Status.PENDING]


def test_rejection_from_waitlist_promotes_nobody(full, organizer):
    _, approved, waiting = full

    assert decide(organizer, waiting[0], "reject").status_code == 200
    assert statuses(*approved, *waiting) == [
        Status.APPROVED,
        Status.APPROVED,
        Status.REJECTED,
        Status.WAITLISTED,
    ]


def test_rejected_person_can_sign_up_again(full, organizer):
    event, _, waiting = full
    decide(organizer, waiting[0], "reject")

    data = sign_up(waiting[0].volunteer, event).json()

    assert (data["status"], data["waitlist_position"], data["comment"]) == ("waitlisted", 2, "")


@pytest.mark.parametrize("decision", ["approve", "reject"])
@pytest.mark.parametrize("status", [Status.WITHDRAWN, Status.REJECTED])
def test_closed_signup_gets_no_decision(event, volunteer, organizer, status, decision):
    signup = Signup.objects.create(event=event, volunteer=volunteer, status=status)

    assert decide(organizer, signup, decision).status_code == 409
    assert statuses(signup) == [status]


# Kto i kiedy decyduje


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_only_organizer_of_event_decides(pending, stranger, administrator, decision):
    signup = pending[0]

    assert decide(None, signup, decision).status_code == 401
    for user in (signup.volunteer, stranger, administrator):
        assert decide(user, signup, decision).status_code == 404
    assert statuses(signup) == [Status.PENDING]


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_blocked_organization_does_not_decide(pending, organizer, decision):
    Organization.objects.update(blocked_at=timezone.now())

    response = decide(organizer, pending[0], decision)

    assert response.status_code == 403
    assert "zablokowana" in response.json()["detail"]
    assert statuses(pending[0]) == [Status.PENDING]


def test_organizer_still_does_not_see_others_as_own(pending, organizer):
    """Uprawnienie do decyzji nie otwiera cudzych zgłoszeń w „moich zgłoszeniach”."""
    client = client_for(organizer)

    assert client.get(URL).json()["results"] == []
    assert client.get(f"{URL}{pending[0].pk}/").status_code == 404
    assert client.post(f"{URL}{pending[0].pk}/withdraw/").status_code == 404


@pytest.mark.parametrize("decision", ["approve", "reject"])
@pytest.mark.parametrize(
    "fields",
    [
        {"status": Event.Status.CANCELLED},
        {"status": Event.Status.FINISHED},
        {"starts_at": in_days(-2), "ends_at": in_days(-1)},
    ],
    ids=["anulowana", "zakończona", "po terminie"],
)
def test_no_decisions_after_event(pending, organizer, fields, decision):
    Event.objects.update(**fields)

    assert decide(organizer, pending[0], decision).status_code == 409
    assert statuses(pending[0]) == [Status.PENDING]


def test_during_event_organizer_decides_but_queue_stands_still(full, organizer, volunteer):
    """W trakcie akcji nikt nie awansuje sam; wolne miejsce może dostać każdy z listy."""
    event, approved, waiting = full
    Event.objects.update(starts_at=timezone.now() - timedelta(hours=1))
    signup = Signup.objects.create(event=event, volunteer=volunteer)

    assert decide(organizer, waiting[1], "approve").status_code == 409
    assert decide(organizer, approved[0], "reject").status_code == 200
    assert statuses(*waiting) == [Status.WAITLISTED, Status.WAITLISTED]

    assert decide(organizer, waiting[1], "approve").status_code == 200
    assert statuses(signup, *waiting) == [Status.PENDING, Status.WAITLISTED, Status.APPROVED]


# Zmiana limitu


def test_limit_lowered_to_approved_moves_pending_to_waitlist(pending, organizer):
    event = pending[0].event
    client, url = client_for(organizer), f"{EVENTS_URL}{event.pk}/"
    decide(organizer, pending[0], "approve")

    data = client.patch(url, {"capacity": 1}, format="json").json()
    assert (data["free_places"], data["waitlist_count"]) == (0, 4)
    assert statuses(*pending) == [Status.APPROVED] + [Status.WAITLISTED] * 4

    client.patch(url, {"capacity": 3}, format="json")
    assert statuses(*pending) == [Status.APPROVED] + [Status.PENDING] * 2 + [Status.WAITLISTED] * 2


# Zdarzenie dla powiadomień i logów


def test_decisions_send_event(
    pending, organizer, people, received, django_capture_on_commit_callbacks
):
    Event.objects.update(capacity=1)

    with django_capture_on_commit_callbacks(execute=True):
        decide(organizer, pending[1], "approve")
        decide(organizer, pending[1], "approve")
        decide(organizer, pending[1], "reject")

    # Druga próba zatwierdzenia jest odmową, więc nic nie wysyła.
    assert received == [
        (people[1], "approved"),
        (people[0], "waitlisted"),
        (people[2], "waitlisted"),
        (people[3], "waitlisted"),
        (people[4], "waitlisted"),
        (people[1], "rejected"),
        (people[0], "promoted"),
    ]


# Równoczesność


@pytest.mark.django_db(transaction=True)
def test_last_place_goes_to_one_of_two_simultaneous_approvals(pending, organizer):
    event = pending[0].event
    services.approve(pending[0])

    responses = run_while_locked(
        event,
        lambda: decide(organizer, pending[1], "approve"),
        lambda: decide(organizer, pending[2], "approve"),
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert event.signups.filter(status=Status.APPROVED).count() == event.capacity
    assert event.signups.filter(status=Status.WAITLISTED).count() == 3


@pytest.mark.django_db(transaction=True)
def test_double_click_approves_once(pending, organizer):
    responses = run_while_locked(
        pending[0].event, *[lambda: decide(organizer, pending[0], "approve")] * 2
    )

    assert sorted(response.status_code for response in responses) == [200, 409]


@pytest.mark.django_db(transaction=True)
def test_withdrawn_signup_is_not_approved_at_the_same_time(pending, organizer):
    _, response = run_while_locked(
        pending[0].event,
        lambda: services.withdraw(pending[0]),
        lambda: decide(organizer, pending[0], "approve"),
    )

    assert response.status_code == 409
    assert statuses(pending[0]) == [Status.WITHDRAWN]


@pytest.mark.django_db(transaction=True)
def test_limit_is_not_lowered_below_simultaneous_approval(pending, organizer):
    event = pending[0].event
    services.approve(pending[0])

    approved, changed = run_while_locked(
        event,
        lambda: decide(organizer, pending[1], "approve"),
        lambda: client_for(organizer).patch(
            f"{EVENTS_URL}{event.pk}/", {"capacity": 1}, format="json"
        ),
    )

    assert (approved.status_code, changed.status_code) == (200, 400)
    event.refresh_from_db()
    assert event.capacity == 2
