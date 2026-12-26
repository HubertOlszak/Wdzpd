"""Rejestracja, aktywacja, logowanie JWT w ciasteczkach, wylogowanie i reset hasła (issue #13)."""

import re

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken

from accounts import services
from conftest import client_for

pytestmark = pytest.mark.django_db

User = get_user_model()

AUTH = "/api/v1/auth"
PASSWORD = "długie-hasło-testowe"
NEW_PASSWORD = "nowe-długie-hasło"


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def member(db):
    """Konto z potwierdzonym adresem, czyli po kliknięciu linku aktywacyjnego."""
    user = User.objects.create_user("ola@example.com", password=PASSWORD)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    return user


def register(api, email="Ola@Example.com", password=PASSWORD, **fields):
    data = {
        "email": email,
        "password1": password,
        "password2": password,
        "terms_accepted": True,
    } | fields
    return api.post(f"{AUTH}/registration/", data, format="json")


def login(api, email="ola@example.com", password=PASSWORD):
    return api.post(f"{AUTH}/login/", {"email": email, "password": password}, format="json")


def link_from_last_email():
    return re.search(r"https?://\S+", mail.outbox[-1].body).group(0)


# Rejestracja i aktywacja


def test_registration_sends_activation_link_to_frontend(api, settings):
    settings.FRONTEND_URL = "https://app.example.com"

    response = register(api)

    assert response.status_code == 201
    assert "messages" not in response.cookies
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["ola@example.com"]
    assert mail.outbox[0].subject.startswith("[Wdzpd] ")
    assert link_from_last_email().startswith("https://app.example.com/aktywacja/")


def test_registration_stores_lowercase_email_and_terms_acceptance(api):
    register(api)

    user = User.objects.get()
    assert user.email == "ola@example.com"
    assert user.terms_accepted_at is not None
    assert user.check_password(PASSWORD)


def test_account_works_only_after_activation(api):
    register(api)

    assert login(api).status_code == 400

    key = link_from_last_email().rstrip("/").rsplit("/", 1)[1]
    assert api.post(f"{AUTH}/registration/verify-email/", {"key": key}).status_code == 200
    assert login(api).status_code == 200


def test_wrong_activation_key_is_rejected(api):
    register(api)

    response = api.post(f"{AUTH}/registration/verify-email/", {"key": "zly-klucz"})

    assert response.status_code == 404
    assert not EmailAddress.objects.filter(verified=True).exists()


@pytest.mark.parametrize("terms", [False, None])
def test_registration_requires_terms(api, terms):
    fields = {"terms_accepted": terms} if terms is not None else {}
    data = {"email": "ola@example.com", "password1": PASSWORD, "password2": PASSWORD} | fields

    response = api.post(f"{AUTH}/registration/", data, format="json")

    assert response.status_code == 400
    assert "terms_accepted" in response.json()
    assert not User.objects.exists()


@pytest.mark.parametrize("password", ["krotkie1", "1234567890123", "password123"])
def test_registration_rejects_weak_password(api, password):
    response = register(api, password=password)

    assert response.status_code == 400
    assert not User.objects.exists()
    assert not mail.outbox


def test_registration_rejects_password_similar_to_email(api):
    response = register(api, email="kowalski.jan@example.com", password="kowalski.jan")

    assert response.status_code == 400
    assert not User.objects.exists()


def test_second_registration_on_same_address_is_rejected(api):
    register(api)

    response = register(api, email="OLA@example.com")

    assert response.status_code == 400
    assert "email" in response.json()
    assert User.objects.count() == 1


def test_activation_email_can_be_resent(api):
    register(api)

    response = api.post(f"{AUTH}/registration/resend-email/", {"email": "ola@example.com"})

    assert response.status_code == 200
    assert len(mail.outbox) == 2


# Logowanie i tokeny


def test_login_sets_http_only_cookies(api, member):
    response = login(api)

    assert response.status_code == 200
    access, refresh = response.cookies["access"], response.cookies["refresh"]
    assert access["httponly"] and refresh["httponly"]
    assert access["samesite"] == refresh["samesite"] == "Lax"
    assert refresh["path"] == "/api/v1/auth/"
    # Refresh token jest tylko w ciasteczku, niedostępny dla JavaScriptu.
    assert response.json()["refresh"] == ""
    assert response.json()["user"] == {
        "id": member.pk,
        "email": "ola@example.com",
        "first_name": "",
        "last_name": "",
        "city": "",
        "location": None,
        "search_radius_km": None,
        "skills": [],
        "categories": [],
        "location_consent": False,
        "has_password": True,
        "is_staff": False,
    }


def test_login_accepts_email_in_any_case(api, member):
    assert login(api, email="OLA@Example.com").status_code == 200


def test_wrong_password_is_rejected(api, member):
    response = login(api, password="inne-długie-hasło")

    assert response.status_code == 400
    assert "access" not in response.cookies


def test_api_uses_access_token_from_cookie_or_header(api, member):
    assert api.get(f"{AUTH}/user/").status_code == 401

    access = login(api).cookies["access"].value
    assert api.get(f"{AUTH}/user/").json()["email"] == "ola@example.com"

    other = APIClient()
    other.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert other.get(f"{AUTH}/user/").status_code == 200


def test_user_edits_name_but_not_email(api, member):
    login(api)

    response = api.patch(
        f"{AUTH}/user/", {"first_name": "Ola", "email": "inny@example.com"}, format="json"
    )

    assert response.status_code == 200
    member.refresh_from_db()
    assert member.first_name == "Ola"
    assert member.email == "ola@example.com"


def test_refresh_rotates_token_and_rejects_used_one(api, member):
    old_refresh = login(api).cookies["refresh"].value

    response = api.post(f"{AUTH}/token/refresh/")

    assert response.status_code == 200
    assert "access" in response.cookies
    new_refresh = response.cookies["refresh"].value
    assert new_refresh != old_refresh
    assert "refresh" not in response.json()

    reused = APIClient().post(f"{AUTH}/token/refresh/", {"refresh": old_refresh})
    assert reused.status_code == 401


def test_logout_clears_cookies_and_blacklists_refresh_token(api, member):
    refresh = login(api).cookies["refresh"].value

    response = api.post(f"{AUTH}/logout/")

    assert response.status_code == 200
    assert response.cookies["access"].value == ""
    assert response.cookies["refresh"].value == ""
    reused = APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh})
    assert reused.status_code == 401


def test_blocked_user_loses_access(api, member):
    refresh = login(api).cookies["refresh"].value

    member.is_active = False
    member.save()

    assert api.get(f"{AUTH}/user/").status_code == 401
    assert APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh}).status_code == 401
    assert login(APIClient()).status_code == 400


def test_superuser_from_console_logs_in_through_api(api):
    User.objects.create_superuser("admin@example.com", password=PASSWORD)

    assert login(api, email="admin@example.com").status_code == 200


def test_login_attempts_are_limited(api, member, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"dj_rest_auth": "3/min"})

    statuses = [login(api, password="inne-długie-hasło").status_code for _ in range(4)]

    assert statuses == [400, 400, 400, 429]


def test_login_limit_is_per_client_behind_proxy(api, member, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"dj_rest_auth": "3/min"})

    def fail_from(forwarded_for):
        api.credentials(HTTP_X_FORWARDED_FOR=forwarded_for)
        return login(api, password="inne-długie-hasło").status_code

    # Ostatni adres dopisuje proxy, a wcześniejsze może zmyślić klient, więc nie omijają limitu.
    assert [fail_from(f"10.0.0.{i}, 203.0.113.1") for i in range(4)] == [400, 400, 400, 429]
    # Limit jednej osoby nie blokuje innych.
    assert fail_from("203.0.113.2") == 400


# Hasło


def test_password_reset_through_frontend_link(api, member, settings):
    settings.FRONTEND_URL = "https://app.example.com"

    response = api.post(f"{AUTH}/password/reset/", {"email": "ola@example.com"})

    assert response.status_code == 200
    link = link_from_last_email()
    match = re.fullmatch(r"https://app\.example\.com/nowe-haslo/([^/]+)/([^/]+)", link)
    assert match
    uid, token = match.groups()

    response = api.post(
        f"{AUTH}/password/reset/confirm/",
        {
            "uid": uid,
            "token": token,
            "new_password1": "nowe-długie-hasło",
            "new_password2": "nowe-długie-hasło",
        },
    )

    assert response.status_code == 200
    assert login(api, password=PASSWORD).status_code == 400
    assert login(api, password="nowe-długie-hasło").status_code == 200


def test_password_reset_link_works_once(api, member):
    api.post(f"{AUTH}/password/reset/", {"email": "ola@example.com"})
    uid, token = link_from_last_email().rstrip("/").rsplit("/", 2)[1:]
    data = {
        "uid": uid,
        "token": token,
        "new_password1": "nowe-długie-hasło",
        "new_password2": "nowe-długie-hasło",
    }

    assert api.post(f"{AUTH}/password/reset/confirm/", data).status_code == 200
    assert api.post(f"{AUTH}/password/reset/confirm/", data).status_code == 400


def test_password_reset_does_not_reveal_unknown_address(api):
    response = api.post(f"{AUTH}/password/reset/", {"email": "nikt@example.com"})

    assert response.status_code == 200
    assert not mail.outbox


def test_password_change_requires_old_password(api, member):
    login(api)
    data = {"new_password1": "nowe-długie-hasło", "new_password2": "nowe-długie-hasło"}

    wrong = api.post(f"{AUTH}/password/change/", data | {"old_password": "inne-długie-hasło"})
    right = api.post(f"{AUTH}/password/change/", data | {"old_password": PASSWORD})

    assert wrong.status_code == 400
    assert right.status_code == 200
    member.refresh_from_db()
    assert member.check_password("nowe-długie-hasło")


# Sesje po zmianie hasła


def session():
    """Nowe logowanie; zwraca klienta i jego tokeny."""
    client = APIClient()
    cookies = login(client).cookies
    return client, cookies["access"].value, cookies["refresh"].value


def works(access, refresh):
    """Czy działają same tokeny, np. skopiowane z przeglądarki."""
    client = APIClient(headers={"Authorization": f"Bearer {access}"})
    refreshed = APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh})
    return client.get(f"{AUTH}/user/").status_code == 200, refreshed.status_code == 200


def change_password(client, old=PASSWORD):
    data = {"old_password": old, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD}
    return client.post(f"{AUTH}/password/change/", data)


def reset_password(api):
    api.post(f"{AUTH}/password/reset/", {"email": "ola@example.com"})
    uid, token = link_from_last_email().rsplit("/", 2)[1:]
    data = {"uid": uid, "token": token}
    return api.post(
        f"{AUTH}/password/reset/confirm/",
        data | {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )


def test_password_reset_ends_all_sessions(api, member):
    _, *first = session()
    client, _, _ = session()
    # Sesja po odświeżeniu ma już inne tokeny niż po zalogowaniu.
    cookies = client.post(f"{AUTH}/token/refresh/").cookies
    second = [cookies["access"].value, cookies["refresh"].value]

    assert reset_password(api).status_code == 200

    assert works(*first) == works(*second) == (False, False)
    assert login(api, password=NEW_PASSWORD).status_code == 200
    assert api.get(f"{AUTH}/user/").status_code == 200


def test_password_change_ends_other_sessions(member):
    client, *old = session()
    _, *other = session()

    response = change_password(client)

    assert response.status_code == 200
    # Bieżąca sesja działa dalej na nowych ciasteczkach, a jej stare tokeny już nie.
    assert response.cookies["access"]["httponly"] and response.cookies["refresh"]["httponly"]
    assert client.get(f"{AUTH}/user/").status_code == 200
    assert client.post(f"{AUTH}/token/refresh/").status_code == 200
    assert works(*other) == works(*old) == (False, False)


def test_rejected_password_change_leaves_sessions(member):
    client, *tokens = session()

    assert change_password(client, old="inne-długie-hasło").status_code == 400

    assert works(*tokens) == (True, True)


def test_password_change_leaves_sessions_of_others(member):
    other = User.objects.create_user("jan@example.com", password=PASSWORD)
    refresh = RefreshToken.for_user(other)
    client, *_ = session()

    change_password(client)

    assert works(refresh.access_token, refresh) == (True, True)


def test_token_issued_during_password_change_does_not_work(member):
    """Logowanie sprawdziło stare hasło, a token wydało już po jego zmianie."""
    logging_in = User.objects.get()
    services.set_password(member, NEW_PASSWORD)

    assert works(RefreshToken.for_user(logging_in).access_token, "")[0] is False


def test_password_change_does_not_undo_simultaneous_block(member):
    """Żądanie wczytało konto, zanim administrator je zablokował i zmienił rolę."""
    client = client_for(member)
    User.objects.update(is_active=False, is_staff=True)

    assert change_password(client).status_code == 200

    user = User.objects.get()
    assert user.check_password(NEW_PASSWORD)
    assert (user.is_active, user.is_staff) == (False, True)


def test_password_change_in_django_session_sets_no_tokens(member):
    client = APIClient()
    client.force_login(member, backend="django.contrib.auth.backends.ModelBackend")

    response = change_password(client)

    assert response.status_code == 200
    assert "access" not in response.cookies
    assert client.get(f"{AUTH}/user/").status_code == 200


@pytest.mark.parametrize(
    ("data", "password"),
    [
        ({"password1": NEW_PASSWORD, "password2": NEW_PASSWORD}, NEW_PASSWORD),
        ({"usable_password": "false", "unset-password": "1"}, None),
    ],
    ids=["nowe", "wyłączone"],
)
def test_password_set_in_django_admin_ends_sessions(client, administrator, member, data, password):
    _, *tokens = session()
    client.force_login(administrator, backend="django.contrib.auth.backends.ModelBackend")

    response = client.post(f"/admin/accounts/user/{member.pk}/password/", data)

    assert response.status_code == 302
    member.refresh_from_db()
    assert member.has_usable_password() == bool(password)
    assert password is None or member.check_password(password)
    assert works(*tokens) == (False, False)


# Dokumentacja API


def test_auth_endpoints_are_in_api_schema(api):
    paths = api.get("/api/schema/", HTTP_ACCEPT="application/json").json()["paths"]

    for path in [
        "/api/v1/auth/registration/",
        "/api/v1/auth/registration/verify-email/",
        "/api/v1/auth/login/",
        "/api/v1/auth/token/refresh/",
        "/api/v1/auth/logout/",
        "/api/v1/auth/password/reset/",
        "/api/v1/auth/password/reset/confirm/",
    ]:
        assert path in paths
