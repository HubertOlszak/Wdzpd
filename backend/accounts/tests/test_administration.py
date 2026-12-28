"""Konta w panelu administratora: lista, blokada i rola administratora (issue #23)."""

import threading
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from accounts import services
from accounts.signals import user_changed
from conftest import client_for
from core.exceptions import Conflict
from organizations.models import Membership, Organization
from signups.models import Signup

from .test_google import FakeGoogle

pytestmark = pytest.mark.django_db

User = get_user_model()

URL = "/api/v1/users/"
AUTH = "/api/v1/auth"
PASSWORD = "długie-hasło-testowe"
DECISIONS = ["block", "unblock", "grant-admin", "revoke-admin"]


@pytest.fixture
def admin(db):
    """Administrator z rolą nadaną przez API, bez uprawnień superużytkownika."""
    return User.objects.create_user("admin@example.com", is_staff=True)


def emails(response):
    assert response.status_code == 200
    return [user["email"] for user in response.json()["results"]]


def decide(administrator, user, decision):
    return client_for(administrator).post(f"{URL}{user.pk}/{decision}/")


def state(user):
    user.refresh_from_db()
    return user.is_active, user.is_staff


# Uprawnienia


@pytest.mark.parametrize("path", ["", "{pk}/"])
def test_only_administrator_reads_accounts(admin, volunteer, organizer, path):
    url = URL + path.format(pk=volunteer.pk)

    assert client_for().get(url).status_code == 401
    # Nikt inny nie widzi tu nawet własnego konta.
    assert client_for(volunteer).get(url).status_code == 403
    assert client_for(organizer).get(url).status_code == 403
    assert client_for(admin).get(url).status_code == 200


@pytest.mark.parametrize("decision", DECISIONS)
def test_only_administrator_decides(admin, volunteer, organizer, decision):
    before = [state(admin), state(volunteer)]

    for user in (admin, volunteer):
        assert decide(None, user, decision).status_code == 401
        assert decide(volunteer, user, decision).status_code == 403
        assert decide(organizer, user, decision).status_code == 403

    assert [state(admin), state(volunteer)] == before


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_account_is_changed_only_by_decisions(admin, volunteer, method):
    response = getattr(client_for(admin), method)(f"{URL}{volunteer.pk}/", {"is_staff": True})

    assert response.status_code == 405
    assert state(volunteer) == (True, False)


# Lista i szczegóły


def test_list_is_searched_by_email_and_name(admin):
    User.objects.create_user("ola@example.com", first_name="Ola", last_name="Łącka")
    tomorrow = timezone.now() + timedelta(days=1)
    User.objects.create_user(
        "jan@example.com", first_name="Jan", last_name="Nowak", date_joined=tomorrow
    )
    client = client_for(admin)

    assert emails(client.get(URL)) == ["admin@example.com", "jan@example.com", "ola@example.com"]
    assert emails(client.get(URL, {"search": "JAN@"})) == ["jan@example.com"]
    assert emails(client.get(URL, {"search": "ola łąc"})) == ["ola@example.com"]
    assert emails(client.get(URL, {"search": "ola nowak"})) == []
    assert emails(client.get(URL, {"ordering": "-date_joined"}))[0] == "jan@example.com"


def test_list_is_filtered_by_state_role_and_organization(admin, volunteer, organizer):
    organization = Organization.objects.get()
    other = Organization.objects.create(name="Druga")
    # Organizator dwóch organizacji ma być na liście raz.
    Membership.objects.create(organization=other, user=organizer)
    services.block(admin, volunteer)
    client = client_for(admin)

    assert emails(client.get(URL, {"blocked": "true"})) == [volunteer.email]
    assert emails(client.get(URL, {"blocked": "false"})) == [admin.email, organizer.email]
    assert emails(client.get(URL, {"role": "administrator"})) == [admin.email]
    assert emails(client.get(URL, {"role": "organizer"})) == [organizer.email]
    assert emails(client.get(URL, {"role": "organizer", "blocked": "true"})) == []
    assert emails(client.get(URL, {"organization": organization.pk})) == [organizer.email]
    assert emails(client.get(URL, {"organization": 0})) == []


@pytest.mark.parametrize(
    "params", [{"role": "nieznana"}, {"blocked": "może"}, {"organization": "abc"}]
)
def test_wrong_filter_is_rejected(admin, params):
    assert client_for(admin).get(URL, params).status_code == 400


def test_account_has_only_data_needed_by_administrator(admin, volunteer):
    client = client_for(admin)
    fields = {
        "id",
        "email",
        "first_name",
        "last_name",
        "blocked",
        "is_staff",
        "is_superuser",
        "date_joined",
    }

    assert client.get(URL).json()["results"][0].keys() == fields
    assert client.get(f"{URL}{volunteer.pk}/").json().keys() == fields | {"organizations"}


def test_details_show_organizations_left_without_organizer(admin, organization, organizer):
    client, url = client_for(admin), f"{URL}{organizer.pk}/"

    assert client.get(url).json()["organizations"] == [
        {
            "id": organization.pk,
            "name": organization.name,
            "status": "approved",
            "blocked_at": None,
            "only_organizer": True,
        }
    ]

    second = User.objects.create_user("drugi@example.com")
    Membership.objects.create(organization=organization, user=second)
    assert not client.get(url).json()["organizations"][0]["only_organizer"]

    # Zablokowany organizator nie poprowadzi organizacji, więc się nie liczy.
    services.block(admin, second)
    assert client.get(url).json()["organizations"][0]["only_organizer"]


def test_missing_account(admin):
    client = client_for(admin)

    for number in (0, 10**30):
        assert client.get(f"{URL}{number}/").status_code == 404
        assert client.post(f"{URL}{number}/block/").status_code == 404


# Blokada na prawdziwych tokenach


@pytest.fixture(params=["email", "google"])
def log_in(request, monkeypatch):
    """Logowanie tego samego konta e-mailem albo przez Google; zwraca klienta i odpowiedź."""
    google = FakeGoogle(monkeypatch)
    user = User.objects.create_user("ola@example.com", password=PASSWORD)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    google.claims["email"] = user.email

    def log_in():
        client = APIClient()
        if request.param == "google":
            response = client.post(f"{AUTH}/google/", {"code": "kod"}, format="json")
        else:
            data = {"email": user.email, "password": PASSWORD}
            response = client.post(f"{AUTH}/login/", data, format="json")
        return client, response

    log_in.user = user
    return log_in


def refresh_with(token):
    return APIClient().post(f"{AUTH}/token/refresh/", {"refresh": token}, format="json")


def test_block_cuts_off_both_tokens_at_once(admin, log_in):
    client, response = log_in()
    first_refresh = response.cookies["refresh"].value
    # Druga sesja, już po rotacji tokenu: blokada musi objąć też tokeny z odświeżenia.
    other = refresh_with(log_in()[1].cookies["refresh"].value).cookies["refresh"].value
    assert client.get(f"{AUTH}/user/").status_code == 200

    assert decide(admin, log_in.user, "block").json()["blocked"] is True
    assert not OutstandingToken.objects.filter(user=log_in.user, blacklistedtoken=None).exists()

    # Access token jest jeszcze ważny, ale już nie działa.
    assert client.get(f"{AUTH}/user/").status_code == 401
    assert refresh_with(first_refresh).status_code == 401
    assert refresh_with(other).status_code == 401
    assert log_in()[1].status_code == 400

    # Po odblokowaniu stare sesje nie wracają, trzeba zalogować się od nowa.
    assert decide(admin, log_in.user, "unblock").json()["blocked"] is False
    assert refresh_with(first_refresh).status_code == 401
    assert refresh_with(other).status_code == 401
    client, response = log_in()
    assert response.status_code == 200
    assert client.get(f"{AUTH}/user/").status_code == 200
    assert refresh_with(response.cookies["refresh"].value).status_code == 200


def test_unblock_revokes_token_issued_during_block(admin, log_in):
    """Token z logowania, które skończyło się tuż po blokadzie, nie był jeszcze unieważniony."""
    refresh = log_in()[1].cookies["refresh"].value
    User.objects.filter(pk=log_in.user.pk).update(is_active=False)

    services.unblock(admin, log_in.user)

    assert refresh_with(refresh).status_code == 401


def test_block_leaves_other_sessions(admin, volunteer, log_in):
    client, response = log_in()

    services.block(admin, volunteer)

    assert client.get(f"{AUTH}/user/").status_code == 200
    assert refresh_with(response.cookies["refresh"].value).status_code == 200


def test_role_works_at_once_with_the_same_token(admin, log_in):
    client, _ = log_in()
    assert client.get(URL).status_code == 403

    assert decide(admin, log_in.user, "grant-admin").json()["is_staff"] is True
    assert client.get(URL).status_code == 200

    assert decide(admin, log_in.user, "revoke-admin").json()["is_staff"] is False
    assert client.get(URL).status_code == 403


# Skutki blokady


def test_block_leaves_signups_and_organizations(admin, organizer, organization, make_event):
    event = make_event(status="published")
    signup = Signup.objects.create(event=event, volunteer=organizer, status="approved")

    services.block(admin, organizer)

    signup.refresh_from_db()
    organization.refresh_from_db()
    assert signup.status == "approved"
    assert organization.blocked_at is None
    assert list(organization.members.all()) == [organizer]
    assert client_for().get(f"/api/v1/events/{event.pk}/").status_code == 200


def test_unblock_restores_role(admin):
    other = User.objects.create_user("drugi@example.com", is_staff=True)

    services.block(admin, other)
    services.unblock(admin, other)

    assert state(other) == (True, True)


# Reguły decyzji


@pytest.mark.parametrize(
    ("fields", "decision"),
    [
        ({"is_active": False}, "block"),
        ({"is_active": True}, "unblock"),
        ({"is_staff": True}, "grant-admin"),
        ({"is_staff": False}, "revoke-admin"),
    ],
)
def test_decision_must_fit_current_state(admin, volunteer, fields, decision):
    User.objects.filter(pk=volunteer.pk).update(**fields)
    before = state(volunteer)

    assert decide(admin, volunteer, decision).status_code == 409
    assert state(volunteer) == before


@pytest.mark.parametrize("decision", ["block", "revoke-admin"])
@pytest.mark.parametrize("superuser", [False, True])
def test_administrator_cannot_cut_off_himself(admin, administrator, decision, superuser):
    me = administrator if superuser else admin

    response = decide(me, me, decision)

    assert response.status_code == 409
    assert "własnego konta" in response.json()["detail"]
    assert state(me) == (True, True)


@pytest.mark.parametrize(
    ("fields", "decision"),
    [
        ({}, "block"),
        ({}, "revoke-admin"),
        ({"is_active": False}, "unblock"),
        ({"is_staff": False}, "grant-admin"),
    ],
)
def test_superuser_is_not_changed_through_api(admin, administrator, fields, decision):
    User.objects.filter(pk=administrator.pk).update(**fields)
    before = state(administrator)

    response = decide(admin, administrator, decision)

    assert response.status_code == 409
    assert "superużytkownika" in response.json()["detail"]
    assert state(administrator) == before


def test_blocked_administrator_can_lose_role(admin):
    other = User.objects.create_user("drugi@example.com", is_staff=True, is_active=False)

    assert decide(admin, other, "revoke-admin").status_code == 200
    assert state(other) == (False, False)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("decision", [services.block, services.revoke_admin])
def test_administrators_cannot_remove_each_other_at_once(admin, decision):
    """Obaj przeszli sprawdzenie uprawnień, zanim zapisała się pierwsza decyzja."""
    other = User.objects.create_user("drugi@example.com", is_staff=True)
    results = []

    def answer():
        try:
            decision(other, admin)
            results.append("zapisana")
        except PermissionDenied:
            results.append("odmowa")
        finally:
            connection.close()

    thread = threading.Thread(target=answer)
    with transaction.atomic():
        decision(admin, other)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "druga decyzja nie czekała na pierwszą"
    thread.join(timeout=10)

    assert results == ["odmowa"]
    assert state(admin) == (True, True)


# Panel admina Django


def save_in_django_admin(client, user, **fields):
    joined = timezone.localtime(user.date_joined)
    data = {
        "email": user.email,
        "date_joined_0": joined.strftime("%Y-%m-%d"),
        "date_joined_1": joined.strftime("%H:%M:%S"),
    }
    response = client.post(f"/admin/accounts/user/{user.pk}/change/", data | fields)
    assert response.status_code == 302
    user.refresh_from_db()


def test_django_admin_does_not_change_block_and_role(client, administrator, volunteer):
    client.force_login(administrator)

    # Bez pola is_active formularz odznaczyłby je, czyli zablokował konto.
    save_in_django_admin(client, volunteer, first_name="Ola", is_staff="on")

    assert volunteer.first_name == "Ola"
    assert state(volunteer) == (True, False)


def test_superuser_is_blocked_after_losing_superuser_status(client, admin, administrator):
    other = User.objects.create_superuser("drugi@example.com")
    client.force_login(administrator)

    save_in_django_admin(client, other)

    assert not other.is_superuser
    assert decide(admin, other, "block").status_code == 200


# Zdarzenie dla logów


@pytest.fixture
def received():
    events = []

    def receiver(sender, user, change, administrator, **kwargs):
        events.append((user.pk, change, administrator.pk))

    user_changed.connect(receiver)
    yield events
    user_changed.disconnect(receiver)


def test_every_decision_sends_event(admin, volunteer, received, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.block(admin, volunteer)
        services.unblock(admin, volunteer)
        services.grant_admin(admin, volunteer)
        services.revoke_admin(admin, volunteer)
        # Przed zatwierdzeniem transakcji nic nie wychodzi.
        assert received == []

    assert received == [
        (volunteer.pk, change, admin.pk)
        for change in ("blocked", "unblocked", "admin_granted", "admin_revoked")
    ]


def test_refused_decision_sends_nothing(
    admin, volunteer, received, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        for administrator, user in [(admin, admin), (volunteer, admin)]:
            with pytest.raises((Conflict, PermissionDenied)):
                services.block(administrator, user)

    assert received == []


def test_broken_receiver_does_not_break_decision(
    admin, volunteer, django_capture_on_commit_callbacks
):
    def broken(**kwargs):
        raise RuntimeError("zapis logów nie działa")

    user_changed.connect(broken)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            assert decide(admin, volunteer, "block").status_code == 200
    finally:
        user_changed.disconnect(broken)

    assert state(volunteer) == (False, False)
