import threading
from datetime import timedelta

import pytest
from django.db import connection, transaction
from django.utils import timezone

from conftest import client_for
from events import services as events
from events.models import Event
from organizations.models import Organization
from signups import services
from signups.models import Signup
from signups.signals import signup_changed

pytestmark = pytest.mark.django_db

URL = "/api/v1/signups/"
EVENTS_URL = "/api/v1/events/"
Status = Signup.Status


def withdraw_url(signup):
    return f"{URL}{signup.pk}/withdraw/"


def sign_up(user, event, **data):
    return client_for(user).post(URL, {"event": event.pk} | data, format="json")


def in_days(days):
    return timezone.now() + timedelta(days=days)


def statuses(*signups):
    return [Signup.objects.get(pk=signup.pk).status for signup in signups]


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


# Zapis


def test_volunteer_signs_up(event, volunteer):
    response = sign_up(volunteer, event)

    assert response.status_code == 201
    signup = Signup.objects.get()
    assert (signup.event, signup.volunteer, signup.status) == (event, volunteer, Status.PENDING)
    data = response.json()
    assert data["id"] == signup.pk
    assert data["status"] == "pending"
    assert data["waitlist_position"] is None
    assert data["event"]["id"] == event.pk
    assert data["event"]["title"] == event.title
    assert data["event"]["organization"]["name"] == event.organization.name


def test_guest_cannot_use_signups(full):
    _, (signup, _), _ = full
    client = client_for()

    assert client.get(URL).status_code == 401
    assert client.post(URL, {"event": signup.event.pk}, format="json").status_code == 401
    assert client.post(withdraw_url(signup)).status_code == 401


def test_volunteer_cannot_set_status_or_other_person(event, volunteer, people):
    response = sign_up(volunteer, event, status="approved", volunteer=people[0].pk)

    assert response.json()["status"] == "pending"
    assert Signup.objects.get().volunteer == volunteer


def test_limit_counts_only_approved(event, people):
    """Oczekujących może być więcej niż miejsc, bo wybiera organizator."""
    assert [sign_up(person, event).json()["status"] for person in people] == ["pending"] * 5


def test_signups_over_limit_wait_in_order(event, people, volunteer):
    for person in people[:2]:
        Signup.objects.create(event=event, volunteer=person, status=Status.APPROVED)

    responses = [sign_up(person, event) for person in (*people[2:], volunteer)]

    assert [response.status_code for response in responses] == [201] * 4
    assert {response.json()["status"] for response in responses} == {"waitlisted"}
    assert [response.json()["waitlist_position"] for response in responses] == [1, 2, 3, 4]


def test_free_place_does_not_let_newcomers_skip_queue(full, volunteer):
    """Zwolnione miejsce czeka na decyzję o awansowanym, więc nowy zapis staje za kolejką."""
    event, approved, waiting = full
    services.withdraw(approved[0])
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]

    data = sign_up(volunteer, event).json()

    assert (data["status"], data["waitlist_position"]) == ("waitlisted", 2)


@pytest.mark.parametrize("status", [Status.PENDING, Status.APPROVED, Status.WAITLISTED])
def test_second_active_signup_is_refused(event, volunteer, status):
    Signup.objects.create(event=event, volunteer=volunteer, status=status)

    response = sign_up(volunteer, event, accept_collisions=True)

    assert response.status_code == 409
    assert "Masz już zgłoszenie" in response.json()["detail"]
    assert Signup.objects.count() == 1


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"status": Event.Status.DRAFT}, 400),
        ({"status": Event.Status.CANCELLED}, 409),
        ({"status": Event.Status.FINISHED, "starts_at": in_days(-1)}, 409),
        ({"status": Event.Status.PUBLISHED, "starts_at": in_days(-1)}, 409),
    ],
    ids=["szkic", "anulowana", "zakończona", "trwa"],
)
def test_signups_are_open_only_before_published_event(event, volunteer, fields, code):
    Event.objects.update(**fields)

    assert sign_up(volunteer, event).status_code == code
    assert not Signup.objects.exists()


def test_event_of_blocked_organization_is_hidden(event, volunteer, organizer):
    Organization.objects.update(blocked_at=timezone.now())

    for user in (volunteer, organizer):
        response = sign_up(user, event)
        assert response.status_code == 400
        assert "event" in response.json()


@pytest.mark.parametrize("value", [None, 0, "x"])
def test_wrong_event_is_rejected(volunteer, value):
    response = client_for(volunteer).post(URL, {"event": value}, format="json")

    assert response.status_code == 400
    assert list(response.json()) == ["event"]


# Kolizje terminów


@pytest.mark.parametrize("status", [Status.PENDING, Status.APPROVED, Status.WAITLISTED])
def test_overlapping_event_needs_consent(event, make_event, volunteer, status):
    other = make_event(
        title="Zbiórka karmy",
        status=Event.Status.PUBLISHED,
        starts_at=event.starts_at + timedelta(hours=1),
        ends_at=event.ends_at + timedelta(hours=1),
    )
    Signup.objects.create(event=other, volunteer=volunteer, status=status)

    response = sign_up(volunteer, event)

    assert response.status_code == 409
    assert response.json()["detail"] == "W tym czasie masz już inną akcję."
    assert [item["title"] for item in response.json()["collisions"]] == ["Zbiórka karmy"]
    assert not event.signups.exists()

    assert sign_up(volunteer, event, accept_collisions=True).status_code == 201


@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"starts_at": 3, "ends_at": 5}, Status.APPROVED),
        ({"starts_at": -2, "ends_at": 0}, Status.APPROVED),
        ({"starts_at": 0, "ends_at": 3, "status": Event.Status.CANCELLED}, Status.APPROVED),
        ({"starts_at": 0, "ends_at": 3}, Status.WITHDRAWN),
        ({"starts_at": 0, "ends_at": 3}, Status.REJECTED),
    ],
    ids=["zaraz po", "tuż przed", "anulowana", "wycofane", "odrzucone"],
)
def test_events_that_do_not_collide(event, make_event, volunteer, fields, status):
    """Akcja trwa trzy godziny; terminy drugiej są w godzinach od jej początku."""
    hours = {
        name: event.starts_at + timedelta(hours=value)
        for name, value in fields.items()
        if name != "status"
    }
    other = make_event(**{"status": Event.Status.PUBLISHED} | fields | hours)
    Signup.objects.create(event=other, volunteer=volunteer, status=status)

    assert sign_up(volunteer, event).status_code == 201


def test_other_people_do_not_collide(event, make_event, volunteer, people):
    other = make_event(status=Event.Status.PUBLISHED)
    Signup.objects.create(event=other, volunteer=people[0])

    assert sign_up(volunteer, event).status_code == 201


# Wycofanie i awans


def test_withdrawal_promotes_first_waiting(full):
    event, approved, waiting = full

    response = client_for(approved[0].volunteer).post(withdraw_url(approved[0]))

    assert response.status_code == 200
    assert response.json()["status"] == "withdrawn"
    # Awansowany czeka na decyzję organizatora, a drugi w kolejce staje się pierwszym.
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]
    data = client_for(waiting[1].volunteer).get(URL).json()["results"][0]
    assert data["waitlist_position"] == 1


def test_each_freed_place_promotes_next_person(full):
    event, approved, waiting = full

    services.withdraw(approved[0])
    services.withdraw(approved[1])
    assert statuses(*waiting) == [Status.PENDING, Status.PENDING]


def test_withdrawal_of_promoted_person_promotes_next(full):
    event, approved, waiting = full
    services.withdraw(approved[0])

    services.withdraw(waiting[0])

    assert statuses(*waiting) == [Status.WITHDRAWN, Status.PENDING]


def test_leaving_waitlist_promotes_nobody(full):
    event, approved, waiting = full

    services.withdraw(waiting[0])

    assert statuses(*approved, *waiting) == [
        Status.APPROVED,
        Status.APPROVED,
        Status.WITHDRAWN,
        Status.WAITLISTED,
    ]


def test_pending_have_priority_over_waitlist(full, volunteer):
    """Kto czeka na decyzję od czasu, gdy były miejsca, zapisał się przed listą rezerwową."""
    event, approved, waiting = full
    Signup.objects.create(event=event, volunteer=volunteer)

    services.withdraw(approved[0])
    assert statuses(*waiting) == [Status.WAITLISTED, Status.WAITLISTED]

    services.withdraw(approved[1])
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]


@pytest.mark.parametrize("status", [Status.WITHDRAWN, Status.REJECTED])
def test_closed_signup_cannot_be_withdrawn(event, volunteer, status):
    signup = Signup.objects.create(event=event, volunteer=volunteer, status=status)

    assert client_for(volunteer).post(withdraw_url(signup)).status_code == 409
    assert statuses(signup) == [status]


@pytest.mark.parametrize(
    "fields",
    [
        {"status": Event.Status.CANCELLED},
        {"status": Event.Status.FINISHED, "starts_at": in_days(-1)},
        {"starts_at": in_days(-1)},
    ],
    ids=["anulowana", "zakończona", "trwa"],
)
def test_signup_is_final_once_event_started_or_cancelled(full, fields):
    event, approved, waiting = full
    Event.objects.update(**fields)

    assert client_for(approved[0].volunteer).post(withdraw_url(approved[0])).status_code == 409
    assert statuses(approved[0], *waiting) == [
        Status.APPROVED,
        Status.WAITLISTED,
        Status.WAITLISTED,
    ]


def test_return_after_withdrawal_goes_to_end_of_queue(full):
    event, _, waiting = full
    first = waiting[0].volunteer
    services.withdraw(waiting[0])

    data = sign_up(first, event).json()

    assert (data["status"], data["waitlist_position"]) == ("waitlisted", 2)
    assert event.signups.filter(volunteer=first).count() == 2


# Zmiana limitu i terminu przez organizatora


def test_higher_limit_promotes_as_many_as_fit(full, organizer):
    event, _, waiting = full
    client, url = client_for(organizer), f"{EVENTS_URL}{event.pk}/"

    data = client.patch(url, {"capacity": 3}, format="json").json()
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]
    assert (data["free_places"], data["waitlist_count"]) == (1, 1)

    client.patch(url, {"capacity": 10}, format="json")
    assert statuses(*waiting) == [Status.PENDING, Status.PENDING]


def test_other_changes_of_event_leave_waitlist(full, organizer):
    event, _, waiting = full

    client_for(organizer).patch(f"{EVENTS_URL}{event.pk}/", {"title": "X"}, format="json")

    assert statuses(*waiting) == [Status.WAITLISTED, Status.WAITLISTED]


def test_ongoing_event_promotes_only_after_new_date(full, organizer):
    event, _, waiting = full
    Event.objects.update(starts_at=in_days(-1))
    client, url = client_for(organizer), f"{EVENTS_URL}{event.pk}/"

    client.patch(url, {"capacity": 3}, format="json")
    assert statuses(*waiting) == [Status.WAITLISTED, Status.WAITLISTED]

    dates = {"starts_at": in_days(1), "ends_at": in_days(2)}
    assert client.patch(url, dates, format="json").status_code == 200
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]


# Odczyt


def test_event_shows_free_places_and_waitlist(full, make_event, people):
    event, approved, _ = full
    Signup.objects.create(event=event, volunteer=people[4], status=Status.REJECTED)
    empty = make_event(status=Event.Status.PUBLISHED, starts_at=in_days(8), ends_at=in_days(9))
    Signup.objects.create(event=empty, volunteer=people[4])

    listed = client_for().get(EVENTS_URL).json()["results"]

    assert [(item["free_places"], item["waitlist_count"]) for item in listed] == [(0, 2), (10, 0)]
    details = client_for().get(f"{EVENTS_URL}{event.pk}/").json()
    assert (details["free_places"], details["waitlist_count"]) == (0, 2)


def test_volunteer_sees_only_own_signups(full, volunteer):
    event, approved, _ = full
    mine = Signup.objects.create(event=event, volunteer=volunteer, status=Status.WITHDRAWN)
    client = client_for(volunteer)

    assert [item["id"] for item in client.get(URL).json()["results"]] == [mine.pk]
    assert client.get(f"{URL}{mine.pk}/").status_code == 200
    assert client.get(f"{URL}{approved[0].pk}/").status_code == 404
    assert client.post(withdraw_url(approved[0])).status_code == 404
    assert statuses(approved[0]) == [Status.APPROVED]


def test_own_signups_are_filtered_from_newest(event, make_event, volunteer):
    other = make_event(status=Event.Status.PUBLISHED)
    old = Signup.objects.create(event=event, volunteer=volunteer, status=Status.WITHDRAWN)
    new = Signup.objects.create(event=event, volunteer=volunteer)
    elsewhere = Signup.objects.create(event=other, volunteer=volunteer)
    client = client_for(volunteer)

    def ids(**params):
        return [item["id"] for item in client.get(URL, params).json()["results"]]

    assert ids() == [elsewhere.pk, new.pk, old.pk]
    assert ids(event=event.pk) == [new.pk, old.pk]
    assert ids(event=event.pk, status="pending") == [new.pk]
    assert client.get(URL, {"status": "nieznany"}).status_code == 400


def test_waitlist_position_ignores_other_events(full, make_event, volunteer, people):
    event, _, _ = full
    other = make_event(status=Event.Status.PUBLISHED, starts_at=in_days(20), ends_at=in_days(21))
    Signup.objects.create(event=other, volunteer=people[0], status=Status.WAITLISTED)

    assert sign_up(volunteer, event).json()["waitlist_position"] == 3


def test_same_time_signups_have_different_positions(full):
    event, _, waiting = full
    event.signups.update(created_at=timezone.now())

    positions = [
        client_for(signup.volunteer).get(f"{URL}{signup.pk}/").json()["waitlist_position"]
        for signup in waiting
    ]

    assert positions == [1, 2]


def test_list_does_not_query_per_signup(make_event, volunteer, django_assert_max_num_queries):
    for _ in range(5):
        Signup.objects.create(event=make_event(), volunteer=volunteer, status=Status.WAITLISTED)

    # Liczba zgłoszeń i zgłoszenia z akcją, organizacją i miejscem w kolejce.
    with django_assert_max_num_queries(2):
        client_for(volunteer).get(URL)


def test_blocked_organization_does_not_hide_own_signup(full):
    _, approved, _ = full
    Organization.objects.update(blocked_at=timezone.now())
    client = client_for(approved[0].volunteer)

    assert len(client.get(URL).json()["results"]) == 1
    assert client.post(withdraw_url(approved[0])).status_code == 200


# Zdarzenie dla powiadomień i logów


def test_changes_send_event(event, people, received, django_capture_on_commit_callbacks):
    Event.objects.update(capacity=1)
    first, second = people[:2]

    with django_capture_on_commit_callbacks(execute=True):
        sign_up(first, event)
        Signup.objects.update(status=Status.APPROVED)
        sign_up(second, event)
        client_for(first).post(withdraw_url(Signup.objects.get(volunteer=first)))
        # Przed zatwierdzeniem transakcji nic nie wychodzi.
        assert received == []

    assert received == [
        (first, "submitted"),
        (second, "waitlisted"),
        (first, "withdrawn"),
        (second, "promoted"),
    ]


def test_refused_signup_sends_nothing(
    event, volunteer, received, django_capture_on_commit_callbacks
):
    Signup.objects.create(event=event, volunteer=volunteer)

    with django_capture_on_commit_callbacks(execute=True):
        sign_up(volunteer, event)

    assert received == []


# Równoczesność


def run_while_locked(event, *tasks):
    """Uruchamia zadania w wątkach, gdy wiersz akcji jest zablokowany, i zwalnia go naraz.

    Zadania startują po kolei, więc czekają na blokadę w kolejności uruchomienia.
    """
    results = [None] * len(tasks)

    def run(number, task):
        try:
            results[number] = task()
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=item) for item in enumerate(tasks)]
    with transaction.atomic():
        Event.objects.select_for_update().get(pk=event.pk)
        for thread in threads:
            thread.start()
            thread.join(timeout=0.5)
        assert all(thread.is_alive() for thread in threads), "zadanie nie czekało na blokadę"
    for thread in threads:
        thread.join(timeout=10)
    return results


@pytest.mark.django_db(transaction=True)
def test_double_click_creates_one_signup(event, volunteer):
    responses = run_while_locked(event, *[lambda: sign_up(volunteer, event)] * 2)

    assert sorted(response.status_code for response in responses) == [201, 409]
    assert event.signups.count() == 1


@pytest.mark.django_db(transaction=True)
def test_simultaneous_signups_get_separate_positions(full, people, volunteer):
    event, _, _ = full

    responses = run_while_locked(
        event, lambda: sign_up(people[4], event), lambda: sign_up(volunteer, event)
    )

    positions = [response.json()["waitlist_position"] for response in responses]
    assert sorted(positions) == [3, 4]


@pytest.mark.django_db(transaction=True)
def test_last_place_goes_to_queue_not_to_simultaneous_signup(full, volunteer):
    """Miejsce zwalnia się w chwili, gdy zapisuje się ktoś nowy."""
    event, approved, waiting = full

    _, response = run_while_locked(
        event, lambda: services.withdraw(approved[0]), lambda: sign_up(volunteer, event)
    )

    assert response.json()["status"] == "waitlisted"
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]


@pytest.mark.django_db(transaction=True)
def test_simultaneous_withdrawals_promote_two_people(full):
    event, approved, waiting = full

    run_while_locked(
        event, lambda: services.withdraw(approved[0]), lambda: services.withdraw(approved[1])
    )

    assert statuses(*waiting) == [Status.PENDING, Status.PENDING]


@pytest.mark.django_db(transaction=True)
def test_double_withdrawal_promotes_one_person(full):
    event, approved, waiting = full

    def withdraw():
        return client_for(approved[0].volunteer).post(withdraw_url(approved[0]))

    responses = run_while_locked(event, withdraw, withdraw)

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert statuses(*waiting) == [Status.PENDING, Status.WAITLISTED]


@pytest.mark.django_db(transaction=True)
def test_signup_waits_for_simultaneous_cancellation(event, volunteer):
    def cancel():
        with transaction.atomic():
            events.cancel(Event.objects.select_for_update().get(pk=event.pk))

    _, response = run_while_locked(event, cancel, lambda: sign_up(volunteer, event))

    assert response.status_code == 409
    assert not event.signups.exists()
