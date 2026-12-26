"""Dane osobowe na żądanie użytkownika: eksport i usunięcie konta (założenia, punkt 3.4)."""

from datetime import timedelta

import pytest
from allauth.socialaccount.models import SocialAccount
from django.utils import timezone

from accounts.models import User
from conftest import LEGNICA, client_for
from dictionaries.models import Category, Skill
from organizations.models import Membership
from signups.models import Signup

pytestmark = pytest.mark.django_db

EXPORT = "/api/v1/auth/user/export/"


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
