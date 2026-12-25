import threading
from datetime import timedelta
from functools import partial

import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone

from conftest import LEGNICA, WROCLAW, client_for
from dictionaries.models import Skill
from events import services
from events.models import Event
from events.signals import event_changed
from events.tasks import finish_ended_events
from organizations.models import Organization
from signups.models import Signup

pytestmark = pytest.mark.django_db

URL = "/api/v1/events/"
Status = Event.Status


def url_of(event, operation=""):
    return f"{URL}{event.pk}/{operation and operation + '/'}"


def titles(response):
    assert response.status_code == 200
    return [event["title"] for event in response.json()["results"]]


def in_days(days):
    return timezone.now() + timedelta(days=days)


def ended():
    """Termin akcji, która już się skończyła."""
    return {"starts_at": in_days(-2), "ends_at": in_days(-1)}


def ongoing():
    return {"starts_at": in_days(-1), "ends_at": in_days(1)}


@pytest.fixture
def draft(make_event, organizer):
    """Szkic akcji organizatora."""
    return make_event()


@pytest.fixture
def published(make_event, organizer):
    return make_event(status=Status.PUBLISHED)


@pytest.fixture
def form(make_event, organization, organizer):
    """Dane z formularza nowej akcji."""
    category = make_event().category
    Event.objects.all().delete()
    return {
        "organization": organization.pk,
        "title": "Zbiórka karmy",
        "description": "Opis",
        "category": category.pk,
        "address": "ul. Parkowa 1",
        "city": "Legnica",
        "starts_at": in_days(7).isoformat(),
        "ends_at": in_days(8).isoformat(),
        "capacity": 5,
    }


@pytest.fixture
def received():
    events = []

    def receiver(sender, event, change, previous, **kwargs):
        events.append((event.pk, change, previous))

    event_changed.connect(receiver)
    yield events
    event_changed.disconnect(receiver)


# Tworzenie


def test_organizer_creates_draft(organization, organizer, form):
    skill = Skill.objects.create(name="Prawo jazdy")
    form |= {"required_skills": [skill.pk], "location": {"lat": 51.207, "lng": 16.161}}

    response = client_for(organizer).post(URL, form, format="json")

    assert response.status_code == 201
    event = Event.objects.get()
    assert event.location == LEGNICA
    data = response.json()
    assert data["id"] == event.pk
    assert data["status"] == "draft"
    assert data["organization"] == {
        "id": organization.pk,
        "name": organization.name,
        "logo": None,
    }
    assert data["category"] == {"id": event.category.pk, "name": "Ekologia"}
    assert data["required_skills"] == [{"id": skill.pk, "name": "Prawo jazdy"}]
    assert data["location"] == {"lat": 51.207, "lng": 16.161}


def test_skills_and_location_are_optional(organizer, form):
    response = client_for(organizer).post(URL, form, format="json")

    assert response.status_code == 201
    assert response.json()["required_skills"] == []
    assert response.json()["location"] is None


def test_new_event_cannot_be_published_at_once(organizer, form):
    response = client_for(organizer).post(URL, form | {"status": "published"}, format="json")

    assert response.json()["status"] == "draft"


def test_only_organizer_creates(form, volunteer, administrator):
    assert client_for().post(URL, form, format="json").status_code == 401
    for user in (volunteer, administrator):
        response = client_for(user).post(URL, form, format="json")
        assert response.status_code == 400
        assert "organization" in response.json()
    assert not Event.objects.exists()


@pytest.mark.parametrize(
    "state",
    [
        {"status": Organization.Status.PENDING},
        {"status": Organization.Status.REJECTED},
        {"blocked_at": timezone.now()},
    ],
    ids=["oczekująca", "odrzucona", "zablokowana"],
)
def test_organization_must_be_approved_and_not_blocked(organizer, form, state):
    Organization.objects.update(**state)

    response = client_for(organizer).post(URL, form, format="json")

    assert response.status_code == 400
    assert "organization" in response.json()


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"starts_at": in_days(-1).isoformat()}, "starts_at"),
        ({"ends_at": in_days(6).isoformat()}, "ends_at"),
        ({"capacity": 0}, "capacity"),
        ({"category": 0}, "category"),
        ({"required_skills": [0]}, "required_skills"),
        ({"location": {"lat": 91, "lng": 16}}, "location"),
        ({"location": {"lat": 51}}, "location"),
        ({"location": "51,16"}, "location"),
        ({"title": ""}, "title"),
    ],
)
def test_wrong_values_are_rejected(organizer, form, changes, field):
    response = client_for(organizer).post(URL, form | changes, format="json")

    assert response.status_code == 400
    assert list(response.json()) == [field]


# Widoczność


@pytest.mark.parametrize(
    ("fields", "listed", "visible"),
    [
        ({"status": Status.PUBLISHED}, True, True),
        ({"status": Status.PUBLISHED} | ongoing(), True, True),
        ({"status": Status.PUBLISHED} | ended(), False, True),
        ({"status": Status.FINISHED} | ended(), False, True),
        ({"status": Status.CANCELLED}, False, True),
        ({"status": Status.DRAFT}, False, False),
    ],
    ids=["opublikowana", "trwa", "po terminie", "zakończona", "anulowana", "szkic"],
)
@pytest.mark.parametrize("logged_in", [False, True])
def test_others_see_published_events(make_event, volunteer, fields, listed, visible, logged_in):
    event = make_event(**fields)
    client = client_for(volunteer if logged_in else None)

    assert titles(client.get(URL)) == ([event.title] if listed else [])
    assert client.get(url_of(event)).status_code == (200 if visible else 404)


def test_blocking_organization_hides_its_events(published, organizer, administrator):
    Organization.objects.update(blocked_at=timezone.now())

    assert titles(client_for().get(URL)) == []
    assert client_for().get(url_of(published)).status_code == 404
    assert client_for(organizer).get(url_of(published)).status_code == 200
    assert client_for(administrator).get(url_of(published)).status_code == 200

    Organization.objects.update(blocked_at=None)
    assert titles(client_for().get(URL)) == [published.title]


def test_list_is_paginated_from_nearest(make_event):
    start = in_days(3)
    for number in range(25):
        make_event(
            title=f"Akcja {number}",
            status=Status.PUBLISHED,
            starts_at=start - timedelta(hours=number // 5),
            ends_at=in_days(4),
        )

    pages = [client_for().get(URL, {"page": page}) for page in (1, 2)]

    assert pages[0].json()["count"] == 25
    expected = [f"Akcja {hour * 5 + n}" for hour in (4, 3, 2, 1, 0) for n in range(5)]
    assert titles(pages[0]) + titles(pages[1]) == expected


def test_list_does_not_query_per_event(make_event, django_assert_max_num_queries):
    skill = Skill.objects.create(name="Prawo jazdy")
    for _ in range(5):
        make_event(status=Status.PUBLISHED).required_skills.add(skill)

    # Liczba akcji, akcje z organizacją i rodzajem, umiejętności.
    with django_assert_max_num_queries(3):
        client_for().get(URL)


def test_mine_lists_own_events_in_every_status(draft, make_event, organization, organizer):
    other = Organization.objects.create(name="Inna", status=Organization.Status.APPROVED)
    make_event(title="Cudza", organization=other)
    make_event(title="Anulowana", status=Status.CANCELLED, starts_at=in_days(6))
    client, url = client_for(organizer), f"{URL}mine/"

    assert titles(client.get(url)) == ["Anulowana", draft.title]
    assert titles(client.get(url, {"status": "draft"})) == [draft.title]
    assert titles(client.get(url, {"organization": other.pk})) == []
    assert client.get(url, {"status": "nieznany"}).status_code == 400
    assert client_for().get(url).status_code == 401


# Edycja


def test_organizer_edits_event(draft, organizer):
    skill = Skill.objects.create(name="Prawo jazdy")
    changes = {"title": "Nowa nazwa", "capacity": 3, "required_skills": [skill.pk]}

    response = client_for(organizer).patch(url_of(draft), changes, format="json")

    assert response.status_code == 200
    assert response.json()["title"] == "Nowa nazwa"
    assert response.json()["required_skills"] == [{"id": skill.pk, "name": "Prawo jazdy"}]
    draft.refresh_from_db()
    assert (draft.title, draft.capacity) == ("Nowa nazwa", 3)
    assert list(draft.required_skills.all()) == [skill]
    assert draft.city == "Legnica"


def test_event_stays_in_its_organization_and_status(draft, organization, organizer):
    other = Organization.objects.create(name="Inna", status=Organization.Status.APPROVED)
    other.members.add(organizer)

    client_for(organizer).patch(
        url_of(draft), {"organization": other.pk, "status": "published"}, format="json"
    )

    draft.refresh_from_db()
    assert draft.organization == organization
    assert draft.status == Status.DRAFT


@pytest.mark.parametrize(
    ("method", "operation"),
    [("patch", ""), ("delete", ""), ("post", "publish"), ("post", "cancel")],
)
def test_only_organizer_of_event_changes_it(
    draft, published, volunteer, administrator, method, operation
):
    def status(user, event):
        return getattr(client_for(user), method)(url_of(event, operation)).status_code

    assert status(None, published) == 401
    assert status(volunteer, published) == 403
    assert status(administrator, published) == 403
    # Nie zdradzamy, że szkic o tym numerze istnieje.
    assert status(volunteer, draft) == 404


@pytest.mark.parametrize(
    ("method", "operation"),
    [("patch", ""), ("delete", ""), ("post", "publish"), ("post", "cancel")],
)
def test_blocked_organization_cannot_change_events(draft, organizer, method, operation):
    Organization.objects.update(blocked_at=timezone.now())

    response = getattr(client_for(organizer), method)(url_of(draft, operation))

    assert response.status_code == 403
    assert "zablokowana" in response.json()["detail"]


@pytest.mark.parametrize(
    "fields",
    [
        {"status": Status.CANCELLED},
        {"status": Status.FINISHED} | ended(),
        {"status": Status.PUBLISHED} | ended(),
    ],
    ids=["anulowana", "zakończona", "po terminie"],
)
def test_closed_event_cannot_be_changed(published, organizer, fields):
    Event.objects.update(**fields)
    client = client_for(organizer)

    assert client.patch(url_of(published), {"title": "X"}, format="json").status_code == 409
    assert client.post(url_of(published, "cancel")).status_code == 409
    published.refresh_from_db()
    assert (published.title, published.status) == ("Sprzątanie parku", fields["status"])


def test_ongoing_event_can_be_prolonged_but_not_moved_to_past(published, organizer):
    Event.objects.update(**ongoing())
    client, url = client_for(organizer), url_of(published)

    assert client.patch(url, {"ends_at": in_days(2)}, format="json").status_code == 200
    response = client.patch(url, {"starts_at": in_days(-3)}, format="json")
    assert response.status_code == 400
    assert "starts_at" in response.json()


def test_new_end_is_compared_with_saved_start(draft, organizer):
    response = client_for(organizer).patch(url_of(draft), {"ends_at": in_days(1)}, format="json")

    assert response.status_code == 400
    assert "ends_at" in response.json()


def test_capacity_cannot_drop_below_approved_signups(
    published, organizer, volunteer, administrator
):
    Signup.objects.create(event=published, volunteer=volunteer, status=Signup.Status.APPROVED)
    Signup.objects.create(event=published, volunteer=administrator, status=Signup.Status.APPROVED)
    Signup.objects.create(event=published, volunteer=organizer)
    client, url = client_for(organizer), url_of(published)

    response = client.patch(url, {"capacity": 1}, format="json")

    assert response.status_code == 400
    assert "(2)" in response.json()["capacity"][0]
    assert client.patch(url, {"capacity": 2}, format="json").status_code == 200


def test_new_address_drops_old_point(draft, organizer):
    client, url = client_for(organizer), url_of(draft)

    assert client.patch(url, {"title": "X", "city": "Legnica"}, format="json").json()["location"]
    assert client.patch(url, {"city": "Wrocław"}, format="json").json()["location"] is None

    point = {"lat": 51.108, "lng": 17.038}
    response = client.patch(url, {"address": "Rynek 1", "location": point}, format="json")
    assert response.json()["location"] == point


def test_half_of_point_is_rejected_on_edit(draft, organizer):
    response = client_for(organizer).patch(
        url_of(draft), {"location": {"lat": 51.1}}, format="json"
    )

    assert response.status_code == 400
    assert "lng" in response.json()["location"]


# Statusy


def test_organizer_publishes_and_cancels(draft, organizer):
    client = client_for(organizer)

    assert client.post(url_of(draft, "publish")).json()["status"] == "published"
    assert titles(client_for().get(URL)) == [draft.title]
    assert client.post(url_of(draft, "cancel")).json()["status"] == "cancelled"
    assert titles(client_for().get(URL)) == []


@pytest.mark.parametrize(
    ("status", "operation"),
    [
        (Status.PUBLISHED, "publish"),
        (Status.CANCELLED, "publish"),
        (Status.FINISHED, "publish"),
        (Status.DRAFT, "cancel"),
    ],
)
def test_forbidden_transitions(draft, organizer, status, operation):
    Event.objects.update(status=status)

    assert client_for(organizer).post(url_of(draft, operation)).status_code == 409
    draft.refresh_from_db()
    assert draft.status == status


def test_not_approved_organization_cannot_publish(draft, organizer):
    Organization.objects.update(status=Organization.Status.PENDING)

    assert client_for(organizer).post(url_of(draft, "publish")).status_code == 409
    draft.refresh_from_db()
    assert draft.status == Status.DRAFT


def test_past_draft_needs_new_date_before_publication(draft, organizer):
    Event.objects.update(**ended())
    client = client_for(organizer)

    assert client.post(url_of(draft, "publish")).status_code == 409

    dates = {"starts_at": in_days(1), "ends_at": in_days(2)}
    assert client.patch(url_of(draft), dates, format="json").status_code == 200
    assert client.post(url_of(draft, "publish")).status_code == 200


def test_only_draft_can_be_deleted(draft, published, organizer):
    client = client_for(organizer)

    assert client.delete(url_of(draft)).status_code == 204
    assert client.delete(url_of(published)).status_code == 409
    assert list(Event.objects.all()) == [published]


@pytest.mark.parametrize(
    "finish", [finish_ended_events.delay, partial(call_command, "finish_events")]
)
def test_ended_events_are_finished(make_event, finish):
    past = make_event(status=Status.PUBLISHED, **ended())
    others = [
        make_event(status=Status.PUBLISHED, **ongoing()),
        make_event(status=Status.DRAFT, **ended()),
        make_event(status=Status.CANCELLED, **ended()),
    ]

    finish()

    past.refresh_from_db()
    assert past.status == Status.FINISHED
    for event in others:
        before = event.status
        event.refresh_from_db()
        assert event.status == before


# Zdarzenie dla powiadomień i logów


def test_status_changes_send_event(
    draft, make_event, organizer, received, django_capture_on_commit_callbacks
):
    past = make_event(status=Status.PUBLISHED, **ended())
    client = client_for(organizer)

    with django_capture_on_commit_callbacks(execute=True):
        client.post(url_of(draft, "publish"))
        client.post(url_of(draft, "cancel"))
        services.finish_ended()
        # Przed zatwierdzeniem transakcji nic nie wychodzi.
        assert received == []

    assert received == [
        (draft.pk, "published", {}),
        (draft.pk, "cancelled", {}),
        (past.pk, "finished", {}),
    ]


@pytest.mark.parametrize(
    ("changes", "announced"),
    [
        ({"starts_at": in_days(5)}, {"starts_at"}),
        ({"city": "Wrocław"}, {"city", "location"}),
        ({"location": {"lat": 51.108, "lng": 17.038}}, {"location"}),
        ({"title": "X", "capacity": 3, "city": "Legnica"}, None),
    ],
    ids=["termin", "miejscowość", "punkt", "bez znaczenia dla zapisanych"],
)
def test_new_date_or_place_sends_event_with_previous_values(
    published, organizer, received, django_capture_on_commit_callbacks, changes, announced
):
    before = {name: getattr(published, name) for name in announced or ()}

    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(organizer).patch(url_of(published), changes, format="json")

    assert response.status_code == 200
    assert received == ([(published.pk, "updated", before)] if announced else [])


def test_draft_edit_and_first_point_send_nothing(
    draft, published, organizer, received, django_capture_on_commit_callbacks
):
    Event.objects.update(location=None)
    client = client_for(organizer)

    with django_capture_on_commit_callbacks(execute=True):
        client.patch(url_of(draft), {"city": "Wrocław"}, format="json")
        client.patch(
            url_of(published), {"location": {"lat": WROCLAW.y, "lng": WROCLAW.x}}, format="json"
        )

    assert received == []
    published.refresh_from_db()
    assert published.location == WROCLAW


# Równoczesność


@pytest.mark.django_db(transaction=True)
def test_edit_waits_for_simultaneous_cancellation(published, organizer):
    """Edycja zaczęta w trakcie anulowania czeka i nie przywraca akcji."""
    responses = []

    def edit():
        try:
            response = client_for(organizer).patch(url_of(published), {"title": "X"}, format="json")
            responses.append(response.status_code)
        finally:
            connection.close()

    thread = threading.Thread(target=edit)
    with transaction.atomic():
        services.cancel(Event.objects.select_for_update().get(pk=published.pk))
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "edycja nie czekała na anulowanie"
    thread.join(timeout=10)

    assert responses == [409]
    published.refresh_from_db()
    assert (published.title, published.status) == ("Sprzątanie parku", Status.CANCELLED)
