import pytest

from conftest import client_for
from dictionaries.models import Category

pytestmark = pytest.mark.django_db

URL = "/api/v1/categories/"


def test_guest_reads_sorted_list():
    Category.objects.create(name="Sport")
    Category.objects.create(name="Ekologia")

    response = client_for().get(URL)

    assert response.status_code == 200
    assert [category["name"] for category in response.json()["results"]] == ["Ekologia", "Sport"]


def test_api_is_read_only(administrator):
    assert client_for(administrator).post(URL, {"name": "Kultura"}).status_code == 405
