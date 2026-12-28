import pytest
from django.contrib.auth import get_user_model
from rest_framework.throttling import SimpleRateThrottle

from accounts.throttling import AddressThrottle

pytestmark = pytest.mark.django_db

PASSWORD = "długie-hasło-testowe"


@pytest.mark.parametrize(
    "url",
    [
        "/admin/accounts/user/",
        "/admin/accounts/user/add/",
        "/admin/dictionaries/category/",
        "/admin/organizations/organization/add/",
        "/admin/events/event/add/",
        "/admin/signups/signup/",
    ],
)
def test_admin_pages_open(client, administrator, url):
    client.force_login(administrator)

    assert client.get(url).status_code == 200


def test_admin_edits_user(client, administrator, volunteer):
    client.force_login(administrator)

    assert client.get(f"/admin/accounts/user/{volunteer.pk}/change/").status_code == 200


# Limit prób logowania


@pytest.fixture
def limit(monkeypatch):
    """Trzy próby na minutę, w panelu i w API."""
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "dj_rest_auth", "3/min")
    get_user_model().objects.create_superuser("admin@example.com", password=PASSWORD)


def log_in(client, password=PASSWORD, address="203.0.113.1"):
    """Loguje przez formularz panelu; zwraca, czy się udało, i treść strony."""
    response = client.post(
        "/admin/login/",
        {"username": "admin@example.com", "password": password},
        HTTP_X_FORWARDED_FOR=address,
    )
    return response.status_code == 302, response.content.decode()


def test_admin_login_attempts_are_limited(client, limit, monkeypatch):
    # Własny zegar, bo zegar kontenera w Docker Desktop potrafi się cofnąć o ponad sekundę.
    now = 1_000_000
    monkeypatch.setattr(AddressThrottle, "timer", lambda self: now)
    for _ in range(3):
        success, page = log_in(client, "inne-długie-hasło")
        assert not success and "Za dużo prób" not in page

    # Poprawne hasło też nie działa, więc zgadujący nie dowie się, że trafił.
    success, page = log_in(client)
    assert not success and "Za dużo prób" in page

    now += 60
    assert log_in(client)[0]


def test_admin_login_limit_is_per_client(client, limit):
    # Wcześniejsze adresy w nagłówku może zmyślić klient, ostatni dopisuje proxy.
    for number in range(3):
        log_in(client, "inne-długie-hasło", f"10.0.0.{number}, 203.0.113.1")

    assert not log_in(client, address="10.0.0.9, 203.0.113.1")[0]
    assert log_in(client, address="203.0.113.2")[0]


def test_admin_login_and_api_share_limit(client, limit):
    data = {"email": "admin@example.com", "password": "inne-długie-hasło"}
    for _ in range(3):
        response = client.post("/api/v1/auth/login/", data, HTTP_X_FORWARDED_FOR="203.0.113.1")
        assert response.status_code == 400

    assert not log_in(client)[0]


def test_admin_login_limit_does_not_depend_on_session(client, limit, volunteer):
    for _ in range(3):
        log_in(client, "inne-długie-hasło")
    client.force_login(volunteer, backend="django.contrib.auth.backends.ModelBackend")

    success, page = log_in(client)
    assert not success and "Za dużo prób" in page
    assert log_in(client, address="203.0.113.2")[0]


def test_opening_login_page_is_not_an_attempt(client, limit):
    for _ in range(4):
        client.get("/admin/login/", HTTP_X_FORWARDED_FOR="203.0.113.1")

    assert log_in(client)[0]
