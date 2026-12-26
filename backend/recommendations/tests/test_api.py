from datetime import timedelta

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from accounts.models import User
from config.settings import RECOMMENDATIONS
from conftest import LEGNICA, WROCLAW, client_for
from dictionaries.models import Category, Skill
from events.models import Event
from organizations.models import Organization
from recommendations.services import Reason
from signups.models import Signup

pytestmark = pytest.mark.django_db

URL = "/api/v1/recommendations/"
Status = Event.Status

WEIGHTS = {
    "interests": 3,
    "nearby": 3,
    "skills": 2,
    "known_organization": 1,
    "similar_events": 1,
}


def in_days(days):
    return timezone.now() + timedelta(days=days)


def km_north(kilometers):
    """Punkt na północ od Legnicy; stopień szerokości ma tu ok. 111,2 km."""
    return Point(LEGNICA.x, LEGNICA.y + kilometers / 111.2, srid=4326)


def recommended(user, **params):
    """Lista par: nazwa akcji i kody powodów."""
    response = client_for(user).get(URL, params)
    assert response.status_code == 200
    return [
        (item["event"]["title"], [reason["code"] for reason in item["reasons"]])
        for item in response.json()["results"]
    ]


def titles(user):
    return [title for title, _ in recommended(user)]


@pytest.fixture(autouse=True)
def _weights(settings):
    # Własne wagi, żeby strojenie ustawień nie psuło testów.
    settings.RECOMMENDATIONS = {"WEIGHTS": dict(WEIGHTS), "DEFAULT_RADIUS_KM": 30}


@pytest.fixture
def publish(make_event):
    """Opublikowana akcja, domyślnie bez niczego, co pasowałoby do profili z tych testów."""
    category = Category.objects.create(name="Kultura")
    organization = Organization.objects.create(
        name="Dom Kultury", status=Organization.Status.APPROVED
    )

    def publish(title, **fields):
        skills = fields.pop("required_skills", [])
        values = {
            "category": category,
            "organization": organization,
            "city": "Gdańsk",
            "location": None,
            "status": Status.PUBLISHED,
        }
        event = make_event(title=title, **values | fields)
        event.required_skills.set(skills)
        return event

    return publish


@pytest.fixture
def ecology(make_event):
    return Category.objects.get(name="Ekologia")


@pytest.fixture
def resident(volunteer):
    """Wolontariusz z obszarem 20 km wokół Legnicy i zgodą na lokalizację."""
    volunteer.city, volunteer.location = "Legnica", LEGNICA
    volunteer.search_radius_km, volunteer.location_consent = 20, True
    volunteer.save()
    return volunteer


def took_part(user, event, status=Signup.Status.APPROVED):
    """Zgłoszenie na akcję, która już się skończyła."""
    Event.objects.filter(pk=event.pk).update(
        status=Status.FINISHED, starts_at=in_days(-2), ends_at=in_days(-1)
    )
    return Signup.objects.create(event=event, volunteer=user, status=status)


# Odpowiedź


def test_guest_has_no_recommendations():
    assert client_for().get(URL).status_code == 401


def test_recommendation_is_event_from_list_with_reasons(volunteer, publish, ecology):
    skill = Skill.objects.create(name="Prawo jazdy")
    publish("Sprzątanie", category=ecology, required_skills=[skill], location=LEGNICA)
    volunteer.categories.add(ecology)

    data = client_for(volunteer).get(URL).json()

    assert data["count"] == 1
    assert data["results"] == [
        {
            "event": client_for().get("/api/v1/events/").json()["results"][0],
            "reasons": [{"code": "interests", "text": "pasuje do Twoich zainteresowań"}],
        }
    ]


def test_every_reason_has_weight_in_settings():
    assert set(Reason.values) == RECOMMENDATIONS["WEIGHTS"].keys() == WEIGHTS.keys()


def test_signing_up_removes_event_from_recommendations(volunteer, publish, ecology):
    event = publish("Sprzątanie", category=ecology)
    publish("Sadzenie drzew", category=ecology, starts_at=in_days(6))
    volunteer.categories.add(ecology)
    assert titles(volunteer) == ["Sadzenie drzew", "Sprzątanie"]

    client_for(volunteer).post("/api/v1/signups/", {"event": event.pk}, format="json")

    assert titles(volunteer) == ["Sadzenie drzew"]


# Które akcje


@pytest.mark.parametrize(
    "fields",
    [
        {"status": Status.DRAFT},
        {"status": Status.CANCELLED},
        {"status": Status.FINISHED},
        {"starts_at": in_days(-1)},
        {"starts_at": in_days(-2), "ends_at": in_days(-1)},
    ],
    ids=["szkic", "anulowana", "zakończona", "trwa", "po terminie"],
)
@pytest.mark.parametrize("matches", [True, False], ids=["pasuje", "nie pasuje"])
def test_only_published_future_events(volunteer, publish, ecology, fields, matches):
    publish("Sprzątanie", category=ecology, **fields)
    if matches:
        volunteer.categories.add(ecology)

    assert recommended(volunteer) == []


@pytest.mark.parametrize(
    "state", [{"blocked_at": timezone.now()}, {"status": Organization.Status.REJECTED}]
)
def test_events_of_hidden_organizations_are_skipped(volunteer, publish, state):
    publish("Sprzątanie")
    Organization.objects.update(**state)

    assert recommended(volunteer) == []


@pytest.mark.parametrize(
    ("statuses", "available"),
    [
        (["approved"], True),
        (["pending", "pending", "pending"], True),
        (["approved", "approved"], False),
        (["approved", "waitlisted"], False),
        (["approved", "rejected", "withdrawn"], True),
    ],
    ids=["jedno miejsce", "oczekujący", "komplet", "ktoś czeka", "zwolnione"],
)
def test_only_events_with_free_places(volunteer, publish, django_user_model, statuses, available):
    event = publish("Sprzątanie", capacity=2)
    for number, status in enumerate(statuses):
        person = django_user_model.objects.create_user(f"osoba{number}@example.com")
        Signup.objects.create(event=event, volunteer=person, status=status)

    assert titles(volunteer) == (["Sprzątanie"] if available else [])


@pytest.mark.parametrize(
    ("status", "available"),
    [("pending", False), ("approved", False), ("rejected", True), ("withdrawn", True)],
)
def test_events_with_own_active_signup_are_skipped(volunteer, publish, status, available):
    Signup.objects.create(event=publish("Sprzątanie"), volunteer=volunteer, status=status)

    assert titles(volunteer) == (["Sprzątanie"] if available else [])


# Pusty profil i brak dopasowań


def test_empty_profile_gets_nearest_events_without_reasons(volunteer, publish):
    publish("Druga", starts_at=in_days(5))
    publish("Pierwsza", starts_at=in_days(4))

    assert recommended(volunteer) == [("Pierwsza", []), ("Druga", [])]


def test_profile_that_matches_nothing_gets_nearest_events(resident, publish, ecology):
    resident.categories.add(ecology)
    resident.skills.add(Skill.objects.create(name="Prawo jazdy"))
    publish("Koncert")

    assert recommended(resident) == [("Koncert", [])]


def test_events_that_do_not_match_are_left_out(volunteer, publish, ecology):
    volunteer.categories.add(ecology)
    publish("Koncert", starts_at=in_days(1))
    publish("Sprzątanie", category=ecology)

    assert recommended(volunteer) == [("Sprzątanie", ["interests"])]


def test_no_events_give_empty_list(volunteer):
    assert client_for(volunteer).get(URL).json()["count"] == 0


# Lokalizacja


def test_nearer_events_come_first_and_only_from_area(resident, publish):
    publish("Za granicą", location=km_north(21), starts_at=in_days(1))
    publish("Przy granicy", location=km_north(19), starts_at=in_days(2))
    publish("W środku", location=km_north(10), starts_at=in_days(3))
    publish("Obok", location=km_north(1), starts_at=in_days(4))

    assert recommended(resident) == [
        ("Obok", ["nearby"]),
        ("W środku", ["nearby"]),
        ("Przy granicy", ["nearby"]),
    ]


def test_radius_comes_from_settings_when_profile_has_none(resident, publish, settings):
    User.objects.update(search_radius_km=None)
    resident.refresh_from_db()
    publish("Akcja", location=km_north(25))

    assert recommended(resident) == [("Akcja", ["nearby"])]
    settings.RECOMMENDATIONS["DEFAULT_RADIUS_KM"] = 24
    assert recommended(resident) == [("Akcja", [])]


def test_point_is_not_used_without_consent(resident, publish):
    # Zapis z pominięciem API, które bez zgody nie zostawiłoby punktu.
    User.objects.update(location_consent=False, city="")
    resident.refresh_from_db()
    publish("Akcja", location=LEGNICA)

    assert resident.location is not None
    assert recommended(resident) == [("Akcja", [])]


@pytest.mark.parametrize(
    ("city", "event_city", "nearby"),
    [
        ("Legnica", "Legnica", True),
        ("łódź", "Łódź", True),
        ("Legnica", "Legnickie Pole", False),
        ("Legnica", "Wrocław", False),
        ("", "Legnica", False),
    ],
)
@pytest.mark.parametrize("has_point", [True, False], ids=["punkt", "bez punktu"])
def test_event_without_point_is_compared_by_city(
    resident, publish, city, event_city, nearby, has_point
):
    User.objects.update(city=city, **({} if has_point else {"location": None}))
    resident.refresh_from_db()
    publish("Akcja", city=event_city)

    assert recommended(resident) == [("Akcja", ["nearby"] if nearby else [])]


def test_city_is_enough_when_profile_has_no_point(volunteer, publish):
    volunteer.city = "Legnica"
    publish("Na miejscu", city="Legnica", location=LEGNICA)
    publish("We Wrocławiu", city="Wrocław", location=WROCLAW)

    assert recommended(volunteer) == [("Na miejscu", ["nearby"])]


def test_distance_is_more_important_than_city(resident, publish):
    """Akcja z punktem poza obszarem nie jest blisko, nawet w tej samej miejscowości."""
    publish("Na obrzeżach", city="Legnica", location=km_north(21))
    publish("Bez punktu", city="Legnica")

    assert titles(resident) == ["Bez punktu"]


# Umiejętności


def test_more_matching_skills_give_more_points(volunteer, publish):
    driving, first_aid, english = (
        Skill.objects.create(name=name) for name in ("Prawo jazdy", "Pierwsza pomoc", "Angielski")
    )
    volunteer.skills.set([driving, first_aid])
    publish("Żadna", required_skills=[english], starts_at=in_days(1))
    publish("Bez wymagań", starts_at=in_days(2))
    publish("Jedna z dwóch", required_skills=[driving, english], starts_at=in_days(3))
    publish("Obie", required_skills=[driving, first_aid], starts_at=in_days(4))

    assert recommended(volunteer) == [("Obie", ["skills"]), ("Jedna z dwóch", ["skills"])]


# Wcześniejsza aktywność


def test_past_events_recommend_their_organization_and_category(
    volunteer, publish, organization, ecology
):
    took_part(volunteer, publish("Dawna", organization=organization, category=ecology))
    publish("Obie", organization=organization, category=ecology, starts_at=in_days(3))
    publish("Organizacja", organization=organization, starts_at=in_days(1))
    publish("Rodzaj", category=ecology, starts_at=in_days(2))
    publish("Obca", starts_at=in_days(1))

    assert recommended(volunteer) == [
        ("Obie", ["known_organization", "similar_events"]),
        ("Organizacja", ["known_organization"]),
        ("Rodzaj", ["similar_events"]),
    ]


@pytest.mark.parametrize("status", ["pending", "waitlisted", "rejected", "withdrawn"])
def test_only_approved_signups_count_as_activity(volunteer, publish, ecology, status):
    took_part(volunteer, publish("Dawna", category=ecology), status)
    publish("Nowa", category=ecology)

    assert recommended(volunteer) == [("Nowa", [])]


@pytest.mark.parametrize(
    "fields",
    [{"status": Status.PUBLISHED, "ends_at": in_days(9)}, {"status": Status.CANCELLED}],
    ids=["dopiero będzie", "anulowana"],
)
def test_events_that_did_not_happen_do_not_count(volunteer, publish, ecology, fields):
    signup = took_part(volunteer, publish("Dawna", category=ecology))
    Event.objects.filter(pk=signup.event_id).update(**fields)
    publish("Nowa", category=ecology)

    assert recommended(volunteer) == [("Nowa", [])]


def test_activity_of_others_does_not_count(volunteer, organizer, publish, ecology):
    took_part(organizer, publish("Dawna", category=ecology))
    publish("Nowa", category=ecology)

    assert recommended(volunteer) == [("Nowa", [])]


# Wagi i kolejność


def test_points_add_up_and_strongest_reason_is_first(resident, publish, ecology):
    skill = Skill.objects.create(name="Prawo jazdy")
    resident.categories.add(ecology)
    resident.skills.add(skill)
    publish("Tylko rodzaj", category=ecology, starts_at=in_days(1))
    # Prawie na granicy obszaru, więc 1,5 punktu z 3, mniej niż za umiejętności.
    publish("Wszystko", category=ecology, required_skills=[skill], location=km_north(19.9))

    assert recommended(resident) == [
        ("Wszystko", ["interests", "skills", "nearby"]),
        ("Tylko rodzaj", ["interests"]),
    ]


def test_weights_come_from_settings(volunteer, publish, ecology, settings):
    skill = Skill.objects.create(name="Prawo jazdy")
    volunteer.categories.add(ecology)
    volunteer.skills.add(skill)
    publish("Rodzaj", category=ecology)
    publish("Umiejętność", required_skills=[skill])
    assert titles(volunteer) == ["Rodzaj", "Umiejętność"]

    settings.RECOMMENDATIONS["WEIGHTS"]["skills"] = 4
    assert titles(volunteer) == ["Umiejętność", "Rodzaj"]

    settings.RECOMMENDATIONS["WEIGHTS"]["skills"] = 0
    assert titles(volunteer) == ["Rodzaj"]


@pytest.mark.parametrize("matches", [True, False], ids=["pasują", "nie pasują"])
def test_equal_points_keep_order_between_pages(volunteer, publish, ecology, matches):
    if matches:
        volunteer.categories.add(ecology)
    start = in_days(3)
    for number in range(25):
        publish(
            f"Akcja {number}",
            category=ecology,
            starts_at=start - timedelta(hours=number // 5),
            ends_at=in_days(4),
        )

    pages = [recommended(volunteer, page=page) for page in (1, 2)]

    assert [len(page) for page in pages] == [20, 5]
    expected = [f"Akcja {hour * 5 + n}" for hour in (4, 3, 2, 1, 0) for n in range(5)]
    assert [title for page in pages for title, _ in page] == expected


def test_list_does_not_query_per_event(
    resident, publish, organization, ecology, django_assert_num_queries
):
    skill = Skill.objects.create(name="Prawo jazdy")
    resident.categories.add(ecology)
    resident.skills.add(skill)
    took_part(resident, publish("Dawna", organization=organization, category=ecology))
    client = client_for(resident)

    for count in (1, 8):
        for number in range(count):
            publish(
                f"Akcja {number}",
                organization=organization,
                category=ecology,
                required_skills=[skill],
                location=LEGNICA,
            )
        # Czy coś pasuje, liczba akcji, akcje z organizacją i rodzajem, umiejętności.
        with django_assert_num_queries(4):
            assert len(client.get(URL).json()["results"][0]["reasons"]) == 5
