"""Profil wolontariusza w `/api/v1/auth/user/`: słowniki, obszar i zgoda na lokalizację (#22)."""

import threading

import pytest
from allauth.account.models import EmailAddress
from django.db import connection, transaction

from accounts.models import User
from conftest import LEGNICA, WROCLAW, client_for
from dictionaries.models import Category, Skill

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/user/"
LEGNICA_JSON = {"lat": 51.207, "lng": 16.161}


def change(user, **data):
    return client_for(user).patch(URL, data, format="json")


def change_during_update(user, data, **fields):
    """Wysyła zmianę profilu, gdy inna transakcja zapisuje w koncie `fields`."""
    responses = []

    def send():
        try:
            responses.append(change(user, **data))
        finally:
            connection.close()

    thread = threading.Thread(target=send)
    with transaction.atomic():
        User.objects.select_for_update().get()
        thread.start()
        thread.join(timeout=0.5)
        assert thread.is_alive()
        User.objects.update(**fields)
    thread.join(timeout=10)
    return responses[0]


@pytest.fixture
def located(volunteer):
    """Wolontariusz z obszarem wokół Legnicy i zgodą na lokalizację."""
    User.objects.filter(pk=volunteer.pk).update(
        city="Legnica", location=LEGNICA, search_radius_km=20, location_consent=True
    )
    volunteer.refresh_from_db()
    return volunteer


@pytest.mark.parametrize("method", ["put", "patch"])
def test_user_fills_profile(volunteer, method):
    skill = Skill.objects.create(name="Prawo jazdy")
    category = Category.objects.create(name="Ekologia")
    data = {
        "first_name": "Zofia",
        "last_name": "Mazur",
        "city": "Legnica",
        "location": LEGNICA_JSON,
        "search_radius_km": 25,
        "location_consent": True,
    }
    client = client_for(volunteer)

    response = getattr(client, method)(
        URL, data | {"skills": [skill.pk], "categories": [category.pk]}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == data | {
        "id": volunteer.pk,
        "email": volunteer.email,
        "skills": [{"id": skill.pk, "name": "Prawo jazdy"}],
        "categories": [{"id": category.pk, "name": "Ekologia"}],
        "has_password": False,
        "is_staff": False,
    }
    assert client_for(User.objects.get()).get(URL).json() == response.json()
    assert User.objects.get().location == LEGNICA


def test_empty_profile_can_be_read(volunteer):
    data = client_for(volunteer).get(URL).json()

    assert (data["city"], data["location"], data["search_radius_km"]) == ("", None, None)
    assert (data["skills"], data["categories"], data["location_consent"]) == ([], [], False)


def test_patch_changes_only_given_fields(located):
    skill = Skill.objects.create(name="Prawo jazdy")
    located.skills.add(skill)

    data = change(located, first_name="Zofia").json()

    assert (data["first_name"], data["city"]) == ("Zofia", "Legnica")
    assert data["location"] == LEGNICA_JSON
    assert data["skills"] == [{"id": skill.pk, "name": "Prawo jazdy"}]
    assert change(located, skills=[]).json()["skills"] == []


def test_address_without_slash_works_too(volunteer):
    """Biblioteka przyjmuje oba adresy, więc oba mają zmieniać profil."""
    response = client_for(volunteer).patch(URL.rstrip("/"), {"city": "Legnica"}, format="json")

    assert response.status_code == 200
    volunteer.refresh_from_db()
    assert volunteer.city == "Legnica"


def test_other_fields_of_account_cannot_be_changed(volunteer):
    data = {"email": "inny@example.com", "is_staff": True, "is_superuser": True, "id": 0}

    assert change(volunteer, **data).json()["is_staff"] is False
    user = User.objects.get()
    assert (user.pk, user.email) == (volunteer.pk, "wolontariusz@example.com")
    assert not user.is_staff and not user.is_superuser


def test_administrator_is_marked_in_account(administrator):
    assert client_for(administrator).get(URL).json()["is_staff"] is True


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"skills": [0]}, "skills"),
        ({"categories": [0]}, "categories"),
        ({"search_radius_km": 0}, "search_radius_km"),
        ({"search_radius_km": 40000}, "search_radius_km"),
        ({"location": {"lat": 91, "lng": 16}, "location_consent": True}, "location"),
        ({"location": {"lat": 51}, "location_consent": True}, "location"),
    ],
)
def test_wrong_values_are_rejected(volunteer, data, field):
    response = change(volunteer, **data)

    assert response.status_code == 400
    assert list(response.json()) == [field]


def test_guest_has_no_profile():
    assert client_for().get(URL).status_code == 401
    assert client_for().patch(URL, {"city": "Legnica"}, format="json").status_code == 401


# Zgoda na lokalizację


@pytest.mark.parametrize("consent", [{}, {"location_consent": False}])
def test_point_requires_consent(volunteer, consent):
    response = change(volunteer, location=LEGNICA_JSON, city="Legnica", **consent)

    assert response.status_code == 400
    assert list(response.json()) == ["location"]
    volunteer.refresh_from_db()
    assert (volunteer.location, volunteer.city) == (None, "")


def test_city_does_not_require_consent(volunteer):
    assert change(volunteer, city="Legnica", search_radius_km=10).json()["city"] == "Legnica"


def test_withdrawing_consent_removes_point(located):
    data = change(located, location_consent=False).json()

    assert (data["location"], data["location_consent"]) == (None, False)
    assert (data["city"], data["search_radius_km"]) == ("Legnica", 20)
    located.refresh_from_db()
    assert located.location is None


def test_withdrawing_consent_in_admin_panel_removes_point(located):
    located.location_consent = False
    located.clean()

    assert located.location is None


@pytest.mark.django_db(transaction=True)
def test_simultaneous_change_does_not_restore_point(located):
    """Zmiana czekająca na wycofanie zgody widzi już konto bez zgody."""
    response = change_during_update(
        located, {"location": LEGNICA_JSON}, location_consent=False, location=None
    )

    assert response.status_code == 400
    assert User.objects.get().location is None


@pytest.mark.django_db(transaction=True)
def test_simultaneous_change_does_not_undo_administrator_decision(volunteer):
    """Zapis profilu nie przywraca blokady ani roli sprzed decyzji administratora."""
    change_during_update(volunteer, {"city": "Legnica"}, is_active=False, is_staff=True)

    user = User.objects.get()
    assert (user.city, user.is_active, user.is_staff) == ("Legnica", False, True)


# Zmiana miejscowości


@pytest.mark.parametrize(
    ("old_city", "data", "location"),
    [
        ("Legnica", {"city": "Wrocław"}, None),
        ("Legnica", {"city": "Wrocław", "location": {"lat": 51.108, "lng": 17.038}}, WROCLAW),
        ("Legnica", {"city": "Legnica"}, LEGNICA),
        ("Legnica", {"city": ""}, LEGNICA),
        ("", {"city": "Legnica"}, LEGNICA),
    ],
    ids=["inna", "inna z punktem", "ta sama", "usunięta", "dopisana"],
)
def test_other_city_without_point_removes_old_one(located, old_city, data, location):
    User.objects.update(city=old_city)

    assert change(located, **data).status_code == 200
    assert User.objects.get().location == location


# Logowanie


def test_login_returns_the_same_profile(located):
    located.set_password("długie-hasło-testowe")
    located.save()
    located.categories.add(Category.objects.create(name="Ekologia"))
    EmailAddress.objects.create(user=located, email=located.email, primary=True, verified=True)
    client = client_for()

    response = client.post(
        "/api/v1/auth/login/",
        {"email": located.email, "password": "długie-hasło-testowe"},
        format="json",
    )

    assert response.status_code == 200
    # To samo konto odczytane z ciasteczkiem, które ustawiło logowanie.
    assert response.json()["user"] == client.get(URL).json()
    assert response.json()["user"]["location"] == LEGNICA_JSON
    assert client.patch(URL, {"city": "Lubin"}, format="json").json()["city"] == "Lubin"


# Dokumentacja API


def test_schema_describes_request_with_ids_and_response_with_names():
    schema = client_for().get("/api/schema/", HTTP_ACCEPT="application/json").json()
    request = schema["components"]["schemas"]["UserUpdateRequest"]["properties"]
    response = schema["components"]["schemas"]["User"]["properties"]

    assert request["skills"]["items"]["type"] == "integer"
    assert response["skills"]["items"] == {"$ref": "#/components/schemas/Skill"}
