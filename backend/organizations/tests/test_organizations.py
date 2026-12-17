import pytest
from django.db import IntegrityError
from django.utils import timezone

from organizations.models import Membership, Organization

pytestmark = pytest.mark.django_db


def test_new_organization_waits_for_approval(organization):
    organization.status = Organization.Status.PENDING

    assert not organization.can_publish


def test_only_approved_and_not_blocked_can_publish(organization):
    assert organization.can_publish

    organization.blocked_at = timezone.now()
    assert not organization.can_publish


def test_user_is_member_once(organization, volunteer):
    Membership.objects.create(organization=organization, user=volunteer)

    assert list(volunteer.organizations.all()) == [organization]
    with pytest.raises(IntegrityError):
        Membership.objects.create(organization=organization, user=volunteer)
