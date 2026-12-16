import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from dictionaries.models import Skill

pytestmark = pytest.mark.django_db

URL = "/api/v1/skills/"


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def volunteer():
    return get_user_model().objects.create_user("wolontariusz")


@pytest.fixture
def administrator():
    return get_user_model().objects.create_user("administrator", is_staff=True)


def test_guest_reads_sorted_list(api):
    Skill.objects.create(name="Prawo jazdy")
    Skill.objects.create(name="Pierwsza pomoc")

    response = api.get(URL)

    assert response.status_code == 200
    assert [skill["name"] for skill in response.json()["results"]] == [
        "Pierwsza pomoc",
        "Prawo jazdy",
    ]


def test_guest_cannot_create(api):
    response = api.post(URL, {"name": "Gotowanie"})

    # 403 przy sesji; po dojściu JWT (issue #13) będzie to 401.
    assert response.status_code in (401, 403)
    assert not Skill.objects.exists()


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_volunteer_cannot_change(api, volunteer, method):
    skill = Skill.objects.create(name="Gotowanie")
    api.force_authenticate(volunteer)

    response = getattr(api, method)(f"{URL}{skill.pk}/", {"name": "Zmienione"})

    assert response.status_code == 403
    skill.refresh_from_db()
    assert skill.name == "Gotowanie"


def test_administrator_creates(api, administrator):
    api.force_authenticate(administrator)

    response = api.post(URL, {"name": "Gotowanie"})

    assert response.status_code == 201
    assert Skill.objects.get().name == "Gotowanie"


def test_duplicate_is_rejected(api, administrator):
    Skill.objects.create(name="Gotowanie")
    api.force_authenticate(administrator)

    response = api.post(URL, {"name": "Gotowanie"})

    assert response.status_code == 400
    assert "name" in response.json()
