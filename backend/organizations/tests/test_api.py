import threading
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from organizations import services
from organizations.models import Membership, Organization
from organizations.signals import organization_decided
from organizations.validators import LOGO_MAX_MB

pytestmark = pytest.mark.django_db

URL = "/api/v1/organizations/"
APPLICATION = {
    "name": "Zielona Legnica",
    "description": "Sprzątamy parki",
    "email": "kontakt@zielona.example",
    "address": "ul. Parkowa 1",
    "city": "Legnica",
}
Status = Organization.Status


def client_for(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


def names(response):
    assert response.status_code == 200
    return [item["name"] for item in response.json()["results"]]


def png(size=(1, 1)):
    buffer = BytesIO()
    Image.new("RGB", size).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def organizer(organization):
    user = get_user_model().objects.create_user("organizator@example.com")
    Membership.objects.create(organization=organization, user=user)
    return user


@pytest.fixture
def pending(organization, organizer):
    """Organizacja organizatora, która czeka na decyzję."""
    organization.status = Status.PENDING
    organization.save()
    return organization


# Zgłoszenie


def test_applicant_becomes_organizer_of_pending_organization(volunteer):
    response = client_for(volunteer).post(URL, APPLICATION)

    assert response.status_code == 201
    organization = Organization.objects.get()
    assert organization.status == Status.PENDING
    assert not organization.can_publish
    assert list(organization.members.all()) == [volunteer]


def test_guest_cannot_apply(db):
    assert client_for().post(URL, APPLICATION).status_code == 401
    assert not Organization.objects.exists()


def test_applicant_cannot_approve_himself_in_application(volunteer):
    decided = {
        "status": "approved",
        "decided_at": timezone.now().isoformat(),
        "rejection_reason": "x",
    }

    response = client_for(volunteer).post(URL, APPLICATION | decided)

    assert response.status_code == 201
    organization = Organization.objects.get()
    assert organization.status == Status.PENDING
    assert organization.decided_at is None
    assert organization.rejection_reason == ""


@pytest.mark.parametrize(
    ("field", "value", "valid"),
    [
        ("nip", "1234563218", True),
        ("nip", "", True),
        ("nip", "1234563219", False),
        ("nip", "123-456-32-18", False),
        ("nip", "١٢٣٤٥٦٣٢١٨", False),
        ("krs", "0000123456", True),
        ("krs", "123456", False),
        ("website", "javascript:alert(1)", False),
    ],
)
def test_registry_numbers_and_website_are_validated(volunteer, field, value, valid):
    response = client_for(volunteer).post(URL, APPLICATION | {field: value})

    assert response.status_code == (201 if valid else 400)
    if not valid:
        assert field in response.json()


# Widoczność


@pytest.mark.parametrize(
    ("status", "blocked", "visible"),
    [
        (Status.APPROVED, False, True),
        (Status.APPROVED, True, False),
        (Status.PENDING, False, False),
        (Status.REJECTED, False, False),
    ],
)
@pytest.mark.parametrize("logged_in", [False, True])
def test_others_see_only_approved_and_not_blocked(
    organization, volunteer, status, blocked, visible, logged_in
):
    Organization.objects.update(status=status, blocked_at=timezone.now() if blocked else None)
    client = client_for(volunteer if logged_in else None)

    assert names(client.get(URL)) == ([organization.name] if visible else [])
    assert client.get(f"{URL}{organization.pk}/").status_code == (200 if visible else 404)


def test_organizer_sees_own_pending_organization_outside_public_list(pending, organizer):
    client = client_for(organizer)

    assert names(client.get(URL)) == []
    assert names(client.get(f"{URL}mine/")) == [pending.name]
    assert client.get(f"{URL}{pending.pk}/").json()["status"] == "pending"


def test_mine_lists_only_own_organizations(organization, administrator, volunteer):
    assert names(client_for(administrator).get(f"{URL}mine/")) == []
    assert names(client_for(volunteer).get(f"{URL}mine/")) == []
    assert client_for().get(f"{URL}mine/").status_code == 401


def test_administrator_filters_queue_and_blocked(administrator):
    def create(name, **fields):
        return Organization.objects.create(**APPLICATION | {"name": name} | fields)

    create("B oczekująca")
    create("A oczekująca")
    create("Zatwierdzona", status=Status.APPROVED)
    create("Zablokowana", status=Status.APPROVED, blocked_at=timezone.now())
    client = client_for(administrator)

    assert len(names(client.get(URL))) == 4
    assert names(client.get(URL, {"status": "pending"})) == ["A oczekująca", "B oczekująca"]
    assert names(client.get(URL, {"status": "pending", "ordering": "created_at"})) == [
        "B oczekująca",
        "A oczekująca",
    ]
    assert names(client.get(URL, {"blocked": "true"})) == ["Zablokowana"]
    assert names(client.get(URL, {"status": "approved", "blocked": "false"})) == ["Zatwierdzona"]
    assert names(client.get(URL, {"search": "zabl"})) == ["Zablokowana"]
    assert client.get(URL, {"status": "nieznany"}).status_code == 400


def test_filters_do_not_reveal_hidden_organizations(pending, volunteer):
    assert names(client_for(volunteer).get(URL, {"status": "pending"})) == []


# Edycja


def test_organizer_edits_own_organization(organization, organizer):
    response = client_for(organizer).patch(f"{URL}{organization.pk}/", {"city": "Wrocław"})

    assert response.status_code == 200
    organization.refresh_from_db()
    assert organization.city == "Wrocław"
    assert organization.status == Status.APPROVED


def test_organizer_cannot_change_decision(pending, organizer):
    response = client_for(organizer).patch(f"{URL}{pending.pk}/", {"status": "approved"})

    assert response.status_code == 200
    pending.refresh_from_db()
    assert pending.status == Status.PENDING


def test_organizer_of_other_organization_cannot_edit(organization, organizer):
    other = Organization.objects.create(**APPLICATION, status=Status.APPROVED)
    hidden = Organization.objects.create(**APPLICATION)
    client = client_for(organizer)

    assert client.patch(f"{URL}{other.pk}/", {"city": "X"}).status_code == 403
    # Nie zdradzamy, że organizacja o tym numerze istnieje.
    assert client.patch(f"{URL}{hidden.pk}/", {"city": "X"}).status_code == 404
    assert not Organization.objects.filter(city="X").exists()


def test_guest_volunteer_and_administrator_cannot_edit(organization, volunteer, administrator):
    url = f"{URL}{organization.pk}/"

    assert client_for().patch(url, {"city": "X"}).status_code == 401
    assert client_for(volunteer).patch(url, {"city": "X"}).status_code == 403
    assert client_for(administrator).patch(url, {"city": "X"}).status_code == 403


def test_blocked_organization_is_read_only_for_organizer(organization, organizer):
    services.block(organization.pk)
    client, url = client_for(organizer), f"{URL}{organization.pk}/"

    response = client.patch(url, {"city": "X"})

    assert response.status_code == 403
    assert "zablokowana" in response.json()["detail"]
    assert client.get(url).json()["blocked_at"]


def test_rejected_organization_returns_to_queue_after_edit(pending, organizer):
    services.reject(pending.pk, "Brak adresu")
    client, url = client_for(organizer), f"{URL}{pending.pk}/"
    assert client.get(url).json()["rejection_reason"] == "Brak adresu"

    response = client.patch(url, {"address": "ul. Nowa 2"})

    assert response.json()["status"] == "pending"
    # Administrator widzi, co było nie tak poprzednio.
    assert response.json()["rejection_reason"] == "Brak adresu"


@pytest.mark.parametrize("method", ["put", "delete"])
def test_no_full_update_or_delete(organization, organizer, method):
    client = client_for(organizer)

    assert getattr(client, method)(f"{URL}{organization.pk}/").status_code == 405


# Decyzje administratora


@pytest.mark.parametrize("decision", ["approve", "reject", "block", "unblock"])
def test_only_administrator_decides(pending, organizer, volunteer, decision):
    url = f"{URL}{pending.pk}/{decision}/"

    assert client_for().post(url, {"reason": "x"}).status_code == 401
    assert client_for(volunteer).post(url, {"reason": "x"}).status_code == 403
    assert client_for(organizer).post(url, {"reason": "x"}).status_code == 403
    pending.refresh_from_db()
    assert pending.status == Status.PENDING
    assert pending.blocked_at is None


def test_approved_organization_can_publish(pending, administrator):
    response = client_for(administrator).post(f"{URL}{pending.pk}/approve/")

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    pending.refresh_from_db()
    assert pending.can_publish
    assert pending.decided_at


def test_rejection_needs_reason(pending, administrator):
    client, url = client_for(administrator), f"{URL}{pending.pk}/reject/"

    assert client.post(url).status_code == 400
    assert client.post(url, {"reason": "  "}).status_code == 400

    response = client.post(url, {"reason": "Brak adresu"})
    assert response.json()["status"] == "rejected"
    assert response.json()["rejection_reason"] == "Brak adresu"


def test_approval_after_rejection_hides_old_reason(pending, administrator):
    services.reject(pending.pk, "Podejrzane dane")

    client_for(administrator).post(f"{URL}{pending.pk}/approve/")

    assert client_for().get(f"{URL}{pending.pk}/").json()["rejection_reason"] == ""


def test_unblocking_restores_previous_state(organization, administrator):
    client, url = client_for(administrator), f"{URL}{organization.pk}/"

    client.post(f"{url}block/")
    organization.refresh_from_db()
    assert not organization.can_publish

    client.post(f"{url}unblock/")
    organization.refresh_from_db()
    assert organization.can_publish


@pytest.mark.parametrize(
    ("fields", "decision"),
    [
        ({"status": Status.APPROVED}, "approve"),
        ({"status": Status.APPROVED}, "reject"),
        ({"status": Status.REJECTED}, "reject"),
        ({"blocked_at": timezone.now()}, "block"),
        ({"blocked_at": None}, "unblock"),
    ],
)
def test_decision_must_fit_current_state(organization, administrator, fields, decision):
    Organization.objects.update(**fields)
    before = Organization.objects.values().get()

    response = client_for(administrator).post(
        f"{URL}{organization.pk}/{decision}/", {"reason": "x"}
    )

    assert response.status_code == 409
    assert Organization.objects.values().get() == before


def test_decision_about_missing_organization(administrator):
    client = client_for(administrator)

    assert client.post(f"{URL}1/approve/").status_code == 404
    assert client.post(f"{URL}{10**30}/approve/").status_code == 404


# Logo


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def test_organizer_uploads_and_removes_logo(organization, organizer, media):
    client, url = client_for(organizer), f"{URL}{organization.pk}/"

    response = client.patch(
        url, {"logo": SimpleUploadedFile("logo.png", png())}, format="multipart"
    )

    assert response.status_code == 200
    assert response.json()["logo"].startswith("http://testserver/media/organizations/logos/")
    assert len(list(media.rglob("*.png"))) == 1

    assert client.patch(url, {"logo": None}, format="json").json()["logo"] is None


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("logo.png", b"<script>alert(1)</script>"),
        ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("logo.gif", png()),
        ("logo.png", png() + b"0" * LOGO_MAX_MB * 1024 * 1024),
    ],
    ids=["nie obraz", "svg", "złe rozszerzenie", "za duży"],
)
def test_wrong_logo_is_rejected(organization, organizer, media, name, content):
    response = client_for(organizer).patch(
        f"{URL}{organization.pk}/", {"logo": SimpleUploadedFile(name, content)}, format="multipart"
    )

    assert response.status_code == 400
    assert "logo" in response.json()
    assert not list(media.rglob("*.*"))


# Zdarzenie dla powiadomień i logów


@pytest.fixture
def received():
    events = []

    def receiver(sender, organization, decision, **kwargs):
        events.append((organization.pk, decision))

    organization_decided.connect(receiver)
    yield events
    organization_decided.disconnect(receiver)


def test_every_decision_sends_event(pending, received, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        services.reject(pending.pk, "Brak adresu")
        services.approve(pending.pk)
        services.block(pending.pk)
        services.unblock(pending.pk)
        # Przed zatwierdzeniem transakcji nic nie wychodzi.
        assert received == []

    assert received == [
        (pending.pk, decision) for decision in ("rejected", "approved", "blocked", "unblocked")
    ]


def test_broken_receiver_does_not_break_decision(
    pending, administrator, django_capture_on_commit_callbacks
):
    def broken(**kwargs):
        raise RuntimeError("serwer poczty nie odpowiada")

    organization_decided.connect(broken)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(administrator).post(f"{URL}{pending.pk}/approve/")
    finally:
        organization_decided.disconnect(broken)

    assert response.status_code == 200


# Równoczesność


@pytest.mark.django_db(transaction=True)
def test_edit_does_not_undo_simultaneous_block(organization, organizer):
    """Edycja zaczęta w trakcie blokowania czeka na decyzję i już jej nie nadpisze."""
    responses = []

    def edit():
        try:
            response = client_for(organizer).patch(f"{URL}{organization.pk}/", {"city": "X"})
            responses.append(response.status_code)
        finally:
            connection.close()

    thread = threading.Thread(target=edit)
    with transaction.atomic():
        services.block(organization.pk)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "edycja nie czekała na decyzję administratora"
    thread.join(timeout=10)

    assert responses == [403]
    organization.refresh_from_db()
    assert organization.blocked_at
    assert organization.city == "Legnica"
