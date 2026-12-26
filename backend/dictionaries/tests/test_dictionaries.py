"""Słowniki umiejętności i rodzajów wolontariatu działają tak samo, więc testy są wspólne."""

import pytest
from django.db import IntegrityError

from conftest import client_for
from dictionaries.models import Category, Skill

pytestmark = pytest.mark.django_db


@pytest.fixture(params=[Skill, Category], ids=["skills", "categories"])
def model(request):
    return request.param


@pytest.fixture
def url(model):
    return {Skill: "/api/v1/skills/", Category: "/api/v1/categories/"}[model]


@pytest.fixture
def add_to_profile(model):
    def add(user, entry):
        (user.skills if model is Skill else user.categories).add(entry)

    return add


# Uprawnienia


def test_guest_reads_sorted_list(model, url):
    model.objects.create(name="Sport")
    model.objects.create(name="Ekologia")

    response = client_for().get(url)

    assert response.status_code == 200
    assert [entry["name"] for entry in response.json()["results"]] == ["Ekologia", "Sport"]


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_only_administrator_changes(model, url, volunteer, organizer, method):
    entry = model.objects.create(name="Ekologia")
    target = url if method == "post" else f"{url}{entry.pk}/"

    for user, status in [(None, 401), (volunteer, 403), (organizer, 403)]:
        assert getattr(client_for(user), method)(target, {"name": "X"}).status_code == status

    assert [entry.name for entry in model.objects.all()] == ["Ekologia"]


def test_administrator_adds_renames_and_deletes(model, url, administrator):
    client = client_for(administrator)

    response = client.post(url, {"name": "Ekologa"})
    assert response.status_code == 201
    entry_url = f"{url}{response.json()['id']}/"

    assert client.patch(entry_url, {"name": "Ekologia"}).json()["name"] == "Ekologia"
    assert client.put(entry_url, {"name": "ekologia"}).json()["name"] == "ekologia"
    assert client.delete(entry_url).status_code == 204
    assert not model.objects.exists()


# Nazwy


@pytest.mark.parametrize(
    "name", ["Żywność i zdrowie", "żYWNOŚĆ I ZDROWIE", "  Żywność  i\u00a0zdrowie "]
)
def test_duplicate_is_rejected(model, url, administrator, name):
    model.objects.create(name="Żywność i zdrowie")
    other = model.objects.create(name="Sport")
    client = client_for(administrator)

    for response in [
        client.post(url, {"name": name}),
        client.patch(f"{url}{other.pk}/", {"name": name}),
    ]:
        assert response.status_code == 400
        assert response.json() == {"name": ["Taka pozycja już jest w słowniku."]}


def test_name_is_saved_without_extra_spaces(model, url, administrator):
    response = client_for(administrator).post(url, {"name": "  Pierwsza   pomoc "})

    assert response.json()["name"] == "Pierwsza pomoc"


def test_blank_name_is_rejected(model, url, administrator):
    assert client_for(administrator).post(url, {"name": "  "}).status_code == 400


def test_database_rejects_duplicate(model):
    model.objects.create(name="Żywność")

    with pytest.raises(IntegrityError):
        model.objects.create(name="żywność")


# Usuwanie


def assert_in_use(response, usage):
    assert response.status_code == 409
    assert usage in response.json()["detail"]


def test_entry_used_in_profile_is_not_deleted(model, url, administrator, volunteer, add_to_profile):
    entry = model.objects.create(name="Sport")
    add_to_profile(volunteer, entry)

    response = client_for(administrator).delete(f"{url}{entry.pk}/")

    assert_in_use(response, "akcje: 0, profile: 1")
    assert model.objects.filter(users=volunteer).exists()


def test_entry_used_in_event_is_not_deleted(administrator, make_event):
    event = make_event()
    skill = Skill.objects.create(name="Prawo jazdy")
    event.required_skills.add(skill)
    client = client_for(administrator)

    for target in [f"skills/{skill.pk}", f"categories/{event.category_id}"]:
        assert_in_use(client.delete(f"/api/v1/{target}/"), "akcje: 1, profile: 0")

    event.refresh_from_db()
    assert list(event.required_skills.all()) == [skill]


def test_used_entry_can_be_renamed(administrator, make_event):
    event = make_event(status="published")

    client_for(administrator).patch(
        f"/api/v1/categories/{event.category_id}/", {"name": "Przyroda"}
    )

    response = client_for().get(f"/api/v1/events/{event.pk}/")
    assert response.json()["category"]["name"] == "Przyroda"


# Panel admina Django


def test_django_admin_checks_name_and_does_not_delete(client, model, administrator):
    entry = model.objects.create(name="Pierwsza pomoc")
    client.force_login(administrator)
    base = f"/admin/dictionaries/{model._meta.model_name}/"

    response = client.post(f"{base}add/", {"name": "pierwsza  pomoc"})

    assert response.status_code == 200
    assert "Taka pozycja już jest w słowniku." in response.content.decode()
    assert client.post(f"{base}{entry.pk}/delete/", {"post": "yes"}).status_code == 403
    assert model.objects.count() == 1
