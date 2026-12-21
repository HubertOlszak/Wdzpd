"""Logowanie i rejestracja kontem Google (issue #15), z udawanym Google."""

from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.client import OAuth2Client, OAuth2Error
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core import mail
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

User = get_user_model()

URL = "/api/v1/auth/google/"
PASSWORD = "długie-hasło-testowe"


class FakeGoogle:
    """Podmienia wymianę kodu na tokeny i odczyt id_token, czyli całą rozmowę z Google."""

    def __init__(self, monkeypatch):
        self.claims = {
            "iss": "https://accounts.google.com",
            "sub": "108000000000000000001",
            "email": "ola@gmail.com",
            "email_verified": True,
            "given_name": "Ola",
            "family_name": "Nowak",
        }
        self.exchanges = []
        self.rejects_code = False
        google = self

        def get_access_token(client, code, *args, **kwargs):
            if google.rejects_code:
                raise OAuth2Error("invalid_grant")
            google.exchanges.append({"code": code, "redirect_uri": client.callback_url})
            return {"access_token": "token-google", "id_token": "id-token", "expires_in": 3599}

        monkeypatch.setattr(OAuth2Client, "get_access_token", get_access_token)
        monkeypatch.setattr(
            "allauth.socialaccount.providers.google.views._verify_and_decode",
            lambda app, credential, verify_signature=True: dict(google.claims),
        )


@pytest.fixture
def google(monkeypatch):
    return FakeGoogle(monkeypatch)


@pytest.fixture
def api():
    return APIClient()


def login_with_google(api, code="kod-z-google"):
    return api.post(URL, {"code": code}, format="json")


def local_account(email="ola@gmail.com", verified=True):
    user = User.objects.create_user(email, password=PASSWORD)
    EmailAddress.objects.create(user=user, email=email, primary=True, verified=verified)
    return user


# Nowe konto


def test_first_login_creates_account(api, google, settings):
    settings.FRONTEND_URL = "https://app.example.com"

    response = login_with_google(api)

    assert response.status_code == 200
    assert google.exchanges == [
        {"code": "kod-z-google", "redirect_uri": "https://app.example.com/logowanie/google"}
    ]
    user = User.objects.get()
    assert (user.email, user.first_name, user.last_name) == ("ola@gmail.com", "Ola", "Nowak")
    assert user.terms_accepted_at is not None
    assert not user.has_usable_password()
    assert EmailAddress.objects.get(user=user).verified
    assert SocialAccount.objects.get(user=user).uid == "108000000000000000001"
    # Bez e-maila aktywacyjnego: adres potwierdził Google.
    assert not mail.outbox


def test_login_sets_the_same_cookies_as_email_login(api, google):
    response = login_with_google(api)

    assert response.cookies["access"]["httponly"]
    assert response.cookies["refresh"]["path"] == "/api/v1/auth/"
    assert response.json()["refresh"] == ""
    assert response.json()["user"]["email"] == "ola@gmail.com"
    assert api.get("/api/v1/auth/user/").status_code == 200


def test_login_leaves_no_django_session(api, google):
    # Zalogowana sesja Django przetrwałaby wylogowanie z JWT i dalej otwierała API.
    login_with_google(api)

    assert not [s for s in Session.objects.all() if "_auth_user_id" in s.get_decoded()]


def test_next_login_uses_the_same_account(api, google):
    first = login_with_google(api).json()["user"]["id"]

    second = login_with_google(APIClient()).json()["user"]["id"]

    assert first == second
    assert User.objects.count() == 1


def test_logout_ends_google_login(api, google):
    refresh = login_with_google(api).cookies["refresh"].value

    assert api.post("/api/v1/auth/logout/").status_code == 200

    assert APIClient().post("/api/v1/auth/token/refresh/", {"refresh": refresh}).status_code == 401


# Konto e-mailowe z tym samym adresem


def test_google_logs_into_verified_email_account(api, google):
    user = local_account()

    response = login_with_google(api)

    assert response.status_code == 200
    assert response.json()["user"]["id"] == user.pk
    assert SocialAccount.objects.get().user == user
    user.refresh_from_db()
    # Konto e-mailowe zostaje, jak było: dalej loguje się też hasłem.
    assert user.check_password(PASSWORD)


def test_google_matches_email_case_insensitively(api, google):
    user = local_account()
    google.claims["email"] = "Ola@Gmail.com"

    assert login_with_google(api).json()["user"]["id"] == user.pk


def test_unverified_email_account_loses_password(api, google):
    # Ktoś założył konto na cudzy adres i nie mógł go potwierdzić. Gdy właściciel adresu
    # zaloguje się przez Google, hasło tamtej osoby przestaje działać.
    user = local_account(verified=False)

    response = login_with_google(api)

    assert response.status_code == 200
    assert response.json()["user"]["id"] == user.pk
    user.refresh_from_db()
    assert not user.has_usable_password()
    # Adres potwierdził Google, więc po resecie hasła zadziała też logowanie e-mailem.
    assert EmailAddress.objects.get(user=user).verified


def test_unverified_google_email_does_not_take_over_account(api, google):
    user = local_account()
    google.claims["email_verified"] = False

    response = login_with_google(api)

    assert response.status_code == 403
    assert "access" not in response.cookies
    assert not SocialAccount.objects.exists()
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


def test_unverified_google_email_does_not_create_account(api, google):
    google.claims["email_verified"] = False

    response = login_with_google(api)

    assert response.status_code == 403
    assert "access" not in response.cookies


# Odmowy


def test_blocked_account_cannot_log_in(api, google):
    login_with_google(APIClient())
    User.objects.update(is_active=False)

    response = login_with_google(api)

    assert response.status_code == 400
    assert "access" not in response.cookies


def test_blocked_email_account_cannot_log_in_with_google(api, google):
    user = local_account()
    user.is_active = False
    user.save()

    response = login_with_google(api)

    assert response.status_code == 400
    assert "access" not in response.cookies


def test_code_rejected_by_google(api, google):
    google.rejects_code = True

    response = login_with_google(api)

    assert response.status_code == 400
    assert not User.objects.exists()


@pytest.mark.parametrize(
    "data", [{}, {"access_token": "token-z-innej-aplikacji"}, {"id_token": "id-token"}]
)
def test_only_authorization_code_is_accepted(api, google, data):
    response = api.post(URL, data, format="json")

    assert response.status_code == 400
    assert "code" in response.json()
    assert not User.objects.exists()


def test_authorization_url_leads_to_google_and_back_to_frontend(api, settings):
    settings.FRONTEND_URL = "https://app.example.com"
    google_settings = settings.SOCIALACCOUNT_PROVIDERS["google"]
    settings.SOCIALACCOUNT_PROVIDERS = {
        "google": google_settings | {"APP": {"client_id": "klient.apps.googleusercontent.com"}}
    }

    response = api.get(URL)

    assert response.status_code == 200
    url = urlsplit(response.json()["authorization_url"])
    params = parse_qs(url.query)
    assert (
        f"{url.scheme}://{url.netloc}{url.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    )
    assert params["client_id"] == ["klient.apps.googleusercontent.com"]
    assert params["redirect_uri"] == ["https://app.example.com/logowanie/google"]
    assert params["response_type"] == ["code"]
    assert set(params["scope"][0].split()) == {"openid", "email", "profile"}
    assert params["state"] == [response.json()["state"]]
    assert response.json()["state"] != api.get(URL).json()["state"]


def test_google_login_is_in_api_schema(api):
    paths = api.get("/api/schema/", HTTP_ACCEPT="application/json").json()["paths"]

    assert "/api/v1/auth/google/" in paths
