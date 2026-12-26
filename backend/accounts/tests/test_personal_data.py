"""Dane osobowe na żądanie użytkownika: eksport i usunięcie konta (założenia, punkt 3.4)."""

import re
import threading
from datetime import timedelta
from io import StringIO

import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.core import mail
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from accounts import services
from accounts.models import User
from accounts.signals import account_deleted
from conftest import LEGNICA, client_for
from core.exceptions import Conflict
from dictionaries.models import Category, Skill
from events.models import Event
from organizations.models import Membership, Organization
from signups import services as signups
from signups.models import Signup
from signups.signals import signup_changed

from .test_google import FakeGoogle

pytestmark = pytest.mark.django_db

AUTH = "/api/v1/auth"
EXPORT = f"{AUTH}/user/export/"
DELETE = f"{AUTH}/user/delete/"
PASSWORD = "długie-hasło-testowe"


@pytest.fixture
def member(db):
    """Konto z hasłem, potwierdzonym adresem i wypełnionym profilem."""
    user = User.objects.create_user(
        "ola@example.com",
        password=PASSWORD,
        first_name="Aleksandra",
        last_name="Mazur",
        city="Chojnów",
        location=LEGNICA,
        search_radius_km=20,
        location_consent=True,
        terms_accepted_at=timezone.now(),
        last_login=timezone.now(),
    )
    user.skills.add(Skill.objects.create(name="Prawo jazdy"))
    user.categories.add(Category.objects.create(name="Sport"))
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    return user


@pytest.fixture
def past_event(make_event):
    start = timezone.now() - timedelta(days=30)
    return make_event(starts_at=start, ends_at=start + timedelta(hours=2), status="finished")


@pytest.fixture
def google(monkeypatch):
    return FakeGoogle(monkeypatch)


def log_in(client=None):
    client = client or APIClient()
    data = {"email": "ola@example.com", "password": PASSWORD}
    response = client.post(f"{AUTH}/login/", data, format="json")
    assert response.status_code == 200
    return client


def delete(user, **data):
    return client_for(user).post(DELETE, data or {"password": PASSWORD}, format="json")


def in_thread(function):
    """Uruchamia funkcję w osobnym połączeniu z bazą; wynik albo wyjątek trafia do listy."""
    results = []

    def run():
        try:
            results.append(function())
        except Exception as error:
            results.append(error)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(timeout=0.5)
    assert thread.is_alive(), "druga operacja nie czekała na pierwszą"
    return thread, results


# Eksport


def test_export_has_all_data_of_account(volunteer, organization, make_event):
    User.objects.filter(pk=volunteer.pk).update(
        first_name="Zofia",
        last_name="Mazur",
        city="Legnica",
        location=LEGNICA,
        search_radius_km=20,
        location_consent=True,
        terms_accepted_at=timezone.now(),
    )
    volunteer.refresh_from_db()
    volunteer.skills.add(Skill.objects.create(name="Prawo jazdy"))
    volunteer.categories.add(Category.objects.create(name="Sport"))
    Membership.objects.create(organization=organization, user=volunteer)
    SocialAccount.objects.create(
        user=volunteer, provider="google", uid="108", extra_data={"name": "Zofia Mazur"}
    )
    past = timezone.now() - timedelta(days=30)
    old = make_event(starts_at=past, ends_at=past + timedelta(hours=2), status="finished")
    Signup.objects.create(event=old, volunteer=volunteer, status="approved", comment="Dziękujemy")
    Signup.objects.create(event=make_event(title="Zbiórka"), volunteer=volunteer)
    # Daty wprost, bo zegar kontenera potrafi się cofnąć między dwoma zapisami.
    Signup.objects.filter(event=old).update(created_at=past)

    response = client_for(volunteer).get(EXPORT)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response["Content-Disposition"] == 'attachment; filename="wdzpd-moje-dane.json"'
    data = response.json()
    profile = client_for(volunteer).get("/api/v1/auth/user/").json()
    assert profile.items() <= data.items()
    assert data["location"] == {"lat": 51.207, "lng": 16.161}
    assert data["terms_accepted_at"] and data["date_joined"] and data["exported_at"]
    assert [(g["uid"], g["extra_data"]) for g in data["google_accounts"]] == [
        ("108", {"name": "Zofia Mazur"})
    ]
    assert [(s["event"]["title"], s["status"], s["comment"]) for s in data["signups"]] == [
        ("Sprzątanie parku", "approved", "Dziękujemy"),
        ("Zbiórka", "pending", ""),
    ]
    assert data["organizations"] == [
        {
            "id": organization.pk,
            "name": organization.name,
            "status": "approved",
            "joined_at": data["organizations"][0]["joined_at"],
        }
    ]


def test_export_has_only_own_data(volunteer, organizer, make_event):
    Signup.objects.create(event=make_event(), volunteer=organizer)

    response = client_for(volunteer).get(EXPORT)

    data = response.json()
    assert (data["signups"], data["organizations"], data["google_accounts"]) == ([], [], [])
    assert organizer.email not in response.content.decode()


def test_export_does_not_reveal_password(volunteer):
    volunteer.set_password("długie-hasło-testowe")
    volunteer.save()

    assert "argon2" not in client_for(volunteer).get(EXPORT).content.decode()


def test_guest_exports_nothing():
    assert client_for().get(EXPORT).status_code == 401


# Usunięcie konta


def test_account_without_history_is_deleted(member):
    client = log_in()
    access, refresh = (client.cookies[name].value for name in ("access", "refresh"))
    SocialAccount.objects.create(user=member, provider="google", uid="108")

    response = client.post(DELETE, {"password": PASSWORD}, format="json")

    assert response.status_code == 204
    assert response.cookies["access"].value == response.cookies["refresh"].value == ""
    assert not User.objects.exists()
    assert not EmailAddress.objects.exists() and not SocialAccount.objects.exists()
    # Skopiowane wcześniej tokeny też nie działają.
    other = APIClient(headers={"Authorization": f"Bearer {access}"})
    assert other.get(f"{AUTH}/user/").status_code == 401
    assert APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh}).status_code == 401


def test_account_with_history_is_anonymised(member, past_event):
    client = log_in()
    refresh = client.cookies["refresh"].value
    SocialAccount.objects.create(
        user=member, provider="google", uid="google-oli", extra_data={"name": "Aleksandra Mazur"}
    )
    signup = Signup.objects.create(
        event=past_event, volunteer=member, status="approved", comment="Pani Mazur, dziękujemy!"
    )

    assert client.post(DELETE, {"password": PASSWORD}, format="json").status_code == 204

    user = User.objects.get()
    assert user.pk == member.pk
    assert user.deleted_at and not user.is_active and not user.has_usable_password()
    assert (user.city, user.location, user.search_radius_km) == ("", None, None)
    assert (user.terms_accepted_at, user.location_consent, user.last_login) == (None, False, None)
    assert not user.skills.exists() and not user.categories.exists()
    signup.refresh_from_db()
    assert (signup.status, signup.volunteer) == ("approved", user)
    assert client.get(f"{AUTH}/user/").status_code == 401
    assert APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh}).status_code == 401
    # W całej bazie nie ma już nic, co wskazuje na tę osobę.
    dump = StringIO()
    call_command("dumpdata", stdout=dump)
    assert "Konto usuni" in dump.getvalue()
    for trace in ("ola@example.com", "Aleksandra", "Mazur", "Chojn", "google-oli"):
        assert trace not in dump.getvalue()


def test_organizer_still_sees_signup_of_deleted_account(member, past_event, organizer):
    Signup.objects.create(event=past_event, volunteer=member, status="approved")

    delete(member)

    response = client_for(organizer).get(f"/api/v1/events/{past_event.pk}/signups/")
    [signup] = response.json()["results"]
    assert signup["status"] == "approved"
    assert (signup["volunteer"]["first_name"], signup["volunteer"]["last_name"]) == (
        "Konto usunięte",
        "",
    )
    assert signup["volunteer"]["email"].endswith("@konto.invalid")


@pytest.mark.parametrize("history", [False, True])
def test_event_for_logs_has_no_personal_data(
    member, past_event, history, django_capture_on_commit_callbacks
):
    if history:
        Signup.objects.create(event=past_event, volunteer=member, status="approved")
    events = []

    def receiver(sender, signal, **kwargs):
        events.append(kwargs)

    account_deleted.connect(receiver)
    with django_capture_on_commit_callbacks(execute=True):
        delete(member)
    account_deleted.disconnect(receiver)

    assert events == [{"user_id": member.pk, "anonymised": history}]


def test_traces_in_django_admin_log_are_erased(
    client, administrator, member, organization, past_event
):
    client.force_login(administrator, backend="django.contrib.auth.backends.ModelBackend")
    data = {"password1": PASSWORD, "password2": PASSWORD}
    client.post(f"/admin/accounts/user/{member.pk}/password/", data)
    response = client.post(
        f"/admin/organizations/organization/{organization.pk}/change/",
        {
            "name": organization.name,
            "description": organization.description,
            "email": organization.email,
            "address": organization.address,
            "city": organization.city,
            "membership_set-TOTAL_FORMS": 1,
            "membership_set-INITIAL_FORMS": 0,
            "membership_set-0-user": member.pk,
        },
    )
    assert response.status_code == 302
    history = f"/admin/organizations/organization/{organization.pk}/history/"
    assert member.email in client.get(history).content.decode()

    assert delete(member).status_code == 204

    dump = StringIO()
    call_command("dumpdata", "admin.logentry", stdout=dump)
    assert member.email not in dump.getvalue()
    assert "Konto usunięte w Fundacja" in client.get(history).content.decode()


# Potwierdzenie


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"password": "inne-długie-hasło"}, "password"),
        ({"password": ""}, "password"),
        ({"password": PASSWORD, "code": "kod"}, "non_field_errors"),
        ({"cokolwiek": 1}, "non_field_errors"),
    ],
)
def test_deletion_requires_confirmation(member, google, data, field):
    google.claims["sub"] = "108"
    SocialAccount.objects.create(user=member, provider="google", uid="108")

    response = delete(member, **data)

    assert response.status_code == 400
    assert list(response.json()) == [field]
    assert User.objects.get().is_active


def test_guest_deletes_nothing(member):
    assert client_for().post(DELETE, {"password": PASSWORD}).status_code == 401
    assert User.objects.get().is_active


def test_google_account_is_confirmed_by_google(google):
    client = APIClient()
    user = client.post(f"{AUTH}/google/", {"code": "kod"}, format="json").json()["user"]
    assert user["has_password"] is False

    assert client.post(DELETE, {"password": PASSWORD}, format="json").status_code == 400
    assert client.post(DELETE, {"code": "nowy-kod"}, format="json").status_code == 204

    assert not User.objects.exists()
    # Kod wymieniony z tym samym adresem powrotu, z którego korzysta logowanie.
    assert [e["code"] for e in google.exchanges] == ["kod", "nowy-kod"]
    assert google.exchanges[0]["redirect_uri"] == google.exchanges[1]["redirect_uri"]


def test_other_google_account_does_not_confirm(member, volunteer, google):
    def refused():
        accounts = list(SocialAccount.objects.values_list("user", "uid"))
        response = delete(member, code="kod")
        assert response.status_code == 400
        assert list(response.json()) == ["code"]
        # Potwierdzenie nikogo nie loguje, więc nie zakłada konta ani nie łączy go z Google.
        assert set(User.objects.filter(is_active=True)) == {member, volunteer}
        return accounts == list(SocialAccount.objects.values_list("user", "uid"))

    assert refused(), "konto bez połączenia z Google"
    SocialAccount.objects.create(user=member, provider="google", uid="inne")
    assert refused(), "połączone z innym kontem Google"
    SocialAccount.objects.create(user=volunteer, provider="google", uid=google.claims["sub"])
    assert refused(), "konto Google połączone z kimś innym"


def test_code_rejected_by_google_does_not_confirm(member, google):
    google.rejects_code = True

    assert delete(member, code="kod").status_code == 400
    assert User.objects.get().is_active


def test_confirmation_attempts_are_limited(member, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"dj_rest_auth": "2/min"})

    statuses = [delete(member, password="inne-długie-hasło").status_code for _ in range(3)]

    assert statuses == [400, 400, 429]


# Zgłoszenia


@pytest.fixture
def received():
    changes = []

    def receiver(sender, signup, change, **kwargs):
        changes.append((signup.pk, change))

    signup_changed.connect(receiver)
    yield changes
    signup_changed.disconnect(receiver)


def test_future_signups_are_withdrawn_and_waitlist_moves(
    member, volunteer, make_event, received, django_capture_on_commit_callbacks
):
    first, second = (make_event(status="published", capacity=1) for _ in range(2))
    mine = Signup.objects.create(event=first, volunteer=member, status="approved")
    waiting = Signup.objects.create(event=first, volunteer=volunteer, status="waitlisted")
    other = Signup.objects.create(event=second, volunteer=volunteer, status="approved")
    queued = Signup.objects.create(event=second, volunteer=member, status="waitlisted")

    with django_capture_on_commit_callbacks(execute=True):
        assert delete(member).status_code == 204

    for signup in (mine, waiting, other, queued):
        signup.refresh_from_db()
    assert (mine.status, waiting.status) == ("withdrawn", "pending")
    assert (queued.status, other.status) == ("withdrawn", "approved")
    assert received == [
        (mine.pk, "withdrawn"),
        (waiting.pk, "promoted"),
        (queued.pk, "withdrawn"),
    ]


def test_closed_events_keep_signups(member, volunteer, past_event, make_event):
    start = timezone.now() - timedelta(hours=1)
    ongoing = make_event(
        starts_at=start, ends_at=start + timedelta(hours=3), status="published", capacity=1
    )
    cancelled = make_event(status="cancelled")
    history = [
        Signup.objects.create(event=event, volunteer=member, status="approved")
        for event in (past_event, ongoing, cancelled)
    ]
    waiting = Signup.objects.create(event=ongoing, volunteer=volunteer, status="waitlisted")

    assert delete(member).status_code == 204

    for signup in history:
        signup.refresh_from_db()
        assert signup.status == "approved"
    waiting.refresh_from_db()
    assert waiting.status == "waitlisted"


@pytest.mark.django_db(transaction=True)
def test_signup_simultaneous_with_deletion_takes_no_place(member, past_event, make_event):
    """Konto zostaje jako anonimowe, więc spóźniony zapis zająłby miejsce nikomu."""
    Signup.objects.create(event=past_event, volunteer=member, status="approved")
    event = make_event(status="published")

    with transaction.atomic():
        services.delete_account(member)
        thread, results = in_thread(lambda: signups.sign_up(member, event))
    thread.join(timeout=10)

    assert isinstance(results[0], Conflict)
    assert not event.signups.exists()


@pytest.mark.django_db(transaction=True)
def test_deletion_waits_for_simultaneous_signup(member, make_event):
    event = make_event(status="published")

    with transaction.atomic():
        signup = signups.sign_up(member, event)
        thread, results = in_thread(lambda: services.delete_account(member))
    thread.join(timeout=10)

    assert results == [None]
    signup.refresh_from_db()
    assert signup.status == "withdrawn"
    assert User.objects.get().deleted_at


@pytest.mark.django_db(transaction=True)
def test_simultaneous_profile_change_does_not_restore_data(member, past_event):
    Signup.objects.create(event=past_event, volunteer=member, status="approved")

    with transaction.atomic():
        services.delete_account(member)
        thread, results = in_thread(
            lambda: client_for(member).patch(f"{AUTH}/user/", {"city": "Lubin"}, format="json")
        )
    thread.join(timeout=10)

    assert results[0].status_code == 404
    assert User.objects.get().city == ""


@pytest.mark.django_db(transaction=True)
def test_second_deletion_at_once_is_rejected(member):
    with transaction.atomic():
        services.delete_account(member)
        thread, results = in_thread(lambda: delete(member))
    thread.join(timeout=10)

    assert results[0].status_code == 409


# Organizacje


@pytest.fixture
def led(member, organization):
    """Organizacja, którą prowadzi tylko `member`."""
    Membership.objects.create(organization=organization, user=member)
    return organization


def test_only_organizer_of_upcoming_event_must_cancel_it_first(member, led, make_event):
    event = make_event(status="published")
    # Odmowa niczego nie zmienia, także zgłoszeń.
    signup = Signup.objects.create(event=make_event(status="published"), volunteer=member)
    client = client_for(member)

    response = delete(member)

    assert response.status_code == 409
    assert led.name in response.json()["detail"]
    signup.refresh_from_db()
    assert signup.status == "pending"
    assert led.members.get() == member

    for each in (event, signup.event):
        assert client.post(f"/api/v1/events/{each.pk}/cancel/").status_code == 200
    assert delete(member).status_code == 204


def test_other_organizer_takes_over(member, led, organizer, make_event):
    event = make_event(status="published")

    assert delete(member).status_code == 204

    assert led.members.get() == organizer
    event.refresh_from_db()
    assert event.status == "published"


def test_blocked_organizer_does_not_take_over(member, led, organizer, make_event):
    make_event(status="published")
    User.objects.filter(pk=organizer.pk).update(is_active=False)

    assert delete(member).status_code == 409


def test_blocked_organization_does_not_stop_deletion(member, led, make_event):
    """Jej akcji organizator nie może anulować, a i tak nikt ich nie widzi."""
    make_event(status="published")
    Organization.objects.update(blocked_at=timezone.now())

    assert delete(member).status_code == 204


def test_organization_without_published_events_is_deleted(
    member, led, make_event, settings, tmp_path, django_capture_on_commit_callbacks
):
    settings.MEDIA_ROOT = tmp_path
    led.logo.save("logo.png", ContentFile(b"logo"))
    make_event(status="draft")

    with django_capture_on_commit_callbacks(execute=True):
        assert delete(member).status_code == 204

    assert not Organization.objects.exists() and not Event.objects.exists()
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_organization_with_history_stays_without_drafts(member, led, past_event, make_event):
    make_event(status="draft")

    assert delete(member).status_code == 204

    assert not led.members.exists()
    assert Event.objects.get() == past_event
    assert client_for().get(f"/api/v1/organizations/{led.pk}/").status_code == 200


def test_organization_with_blocked_organizer_stays(member, led, organizer):
    """Po odblokowaniu dalej ją prowadzi."""
    User.objects.filter(pk=organizer.pk).update(is_active=False)

    assert delete(member).status_code == 204

    assert led.members.get() == organizer


@pytest.mark.django_db(transaction=True)
def test_last_two_organizers_cannot_leave_at_once(member, led, organizer, make_event):
    make_event(status="published")

    with transaction.atomic():
        services.delete_account(member)
        thread, results = in_thread(lambda: services.delete_account(organizer))
    thread.join(timeout=10)

    assert isinstance(results[0], Conflict)
    assert led.members.get() == organizer


# Administrator


@pytest.mark.parametrize("role", ["is_staff", "is_superuser"])
def test_administrator_must_lose_role_first(member, role):
    User.objects.update(**{role: True})
    member.refresh_from_db()

    response = delete(member)

    assert response.status_code == 409
    assert "administratora" in response.json()["detail"]
    assert User.objects.get().is_active

    User.objects.update(**{role: False})
    assert delete(member).status_code == 204


def test_anonymised_account_is_closed_for_administrator(administrator, member, past_event):
    Signup.objects.create(event=past_event, volunteer=member, status="approved")
    delete(member)
    client = client_for(administrator)

    assert [u["id"] for u in client.get("/api/v1/users/").json()["results"]] == [administrator.pk]
    assert client.get("/api/v1/users/", {"blocked": "true"}).json()["results"] == []
    assert client.get(f"/api/v1/users/{member.pk}/").status_code == 404
    assert client.post(f"/api/v1/users/{member.pk}/unblock/").status_code == 404
    # Administrator otworzył konto tuż przed usunięciem.
    with pytest.raises(Conflict, match="usunięte"):
        services.unblock(administrator, User.objects.get(pk=member.pk))


# Powrót


@pytest.mark.parametrize("history", [False, True])
def test_address_can_be_registered_again(member, past_event, history):
    if history:
        Signup.objects.create(event=past_event, volunteer=member, status="approved")
    delete(member)
    data = {"email": "ola@example.com", "password1": PASSWORD, "password2": PASSWORD}
    api = APIClient()

    response = api.post(f"{AUTH}/registration/", data | {"terms_accepted": True}, format="json")

    assert response.status_code == 201
    key = re.search(r"/aktywacja/(\S+)", mail.outbox[-1].body).group(1)
    assert api.post(f"{AUTH}/registration/verify-email/", {"key": key}).status_code == 200
    log_in(api)
    # Nowe konto, bez profilu i historii poprzedniego.
    export = api.get(EXPORT).json()
    assert export["id"] != member.pk
    assert (export["first_name"], export["city"], export["signups"]) == ("", "", [])


@pytest.mark.parametrize("history", [False, True])
def test_google_login_creates_new_account_after_deletion(google, past_event, history):
    client = APIClient()
    old = client.post(f"{AUTH}/google/", {"code": "kod"}, format="json").json()["user"]["id"]
    if history:
        Signup.objects.create(event=past_event, volunteer_id=old, status="approved")
    assert client.post(DELETE, {"code": "kod"}, format="json").status_code == 204

    new = APIClient().post(f"{AUTH}/google/", {"code": "kod"}, format="json").json()["user"]

    assert new["id"] != old
    assert new["email"] == "ola@gmail.com"
