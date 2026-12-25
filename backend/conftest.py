"""Wspólne dane testowe dla wszystkich modułów."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from config import celery_app
from dictionaries.models import Category
from events.models import Event
from organizations.models import Membership, Organization

WROCLAW = Point(17.038, 51.108, srid=4326)
LEGNICA = Point(16.161, 51.207, srid=4326)


def client_for(user=None):
    """Klient API zalogowany jako `user`; bez argumentu to gość."""
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


@pytest.fixture(autouse=True, scope="session")
def _eager_tasks():
    # Zadania wykonują się od razu, w procesie testu, bez Redisa i workera.
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)


@pytest.fixture(autouse=True)
def _clear_cache():
    # Limity zapytań do logowania liczą się w cache; każdy test zaczyna od zera.
    cache.clear()


@pytest.fixture
def volunteer(db):
    return get_user_model().objects.create_user("wolontariusz@example.com")


@pytest.fixture
def administrator(db):
    return get_user_model().objects.create_superuser("administrator@example.com")


@pytest.fixture
def organization(db):
    return Organization.objects.create(
        name="Fundacja Przykładowa",
        description="Opis",
        email="kontakt@example.com",
        address="ul. Przykładowa 1",
        city="Legnica",
        status=Organization.Status.APPROVED,
    )


@pytest.fixture
def organizer(organization):
    user = get_user_model().objects.create_user("organizator@example.com")
    Membership.objects.create(organization=organization, user=user)
    return user


@pytest.fixture
def make_event(organization):
    category = Category.objects.create(name="Ekologia")

    def make(**fields):
        start = timezone.now() + timedelta(days=7)
        values = {
            "organization": organization,
            "title": "Sprzątanie parku",
            "description": "Opis",
            "category": category,
            "address": "Park Miejski",
            "city": "Legnica",
            "location": LEGNICA,
            "starts_at": start,
            "ends_at": start + timedelta(hours=3),
            "capacity": 10,
        } | fields
        return Event.objects.create(**values)

    return make
