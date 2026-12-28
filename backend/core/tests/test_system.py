import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.management import call_command
from django.db import DatabaseError, connection


@pytest.mark.django_db
def test_health_ok(client, settings):
    settings.APP_VERSION = "67bd44f"

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "67bd44f"}


def test_health_without_database(client, monkeypatch):
    def broken_cursor():
        raise DatabaseError("tajne szczegóły połączenia")

    monkeypatch.setattr(connection, "cursor", broken_cursor)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "version": ""}


def test_docs_and_schema_are_public(client):
    assert client.get("/docs").status_code == 200

    schema = client.get("/api/schema/", headers={"accept": "application/json"}).json()
    assert schema["openapi"].startswith("3.")
    assert "/api/v1/skills/" in schema["paths"]


def test_schema_has_no_warnings():
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", "/dev/null")


@pytest.mark.django_db
def test_no_missing_migrations():
    call_command("makemigrations", "--check", "--dry-run")


@pytest.mark.django_db
def test_passwords_use_argon2():
    user = get_user_model().objects.create_user("ola@example.com", password="długie-hasło-testowe")

    assert user.password.startswith("argon2")


@pytest.mark.django_db
def test_postgis_measures_distance():
    """GDAL i GEOS są w obrazie, a baza ma PostGIS: Wrocław i Legnica dzieli ok. 60 km."""
    wroclaw, legnica = Point(17.038, 51.108, srid=4326), Point(16.161, 51.207, srid=4326)

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_Distance(%s::geography, %s::geography)", [wroclaw.ewkt, legnica.ewkt]
        )
        metres = cursor.fetchone()[0]

    assert 60_000 < metres < 65_000
