"""Decyzje administratora o organizacjach.

Każda blokuje wiersz organizacji do końca transakcji, więc równoczesna decyzja albo edycja
profilu nie nadpisze jej starymi danymi. Po zapisie wychodzi zdarzenie `organization_decided`.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.exceptions import Conflict
from core.signals import send_after_commit

from .models import Organization
from .signals import Decision, organization_decided


def _lock(organization_id):
    return get_object_or_404(Organization.objects.select_for_update(), pk=organization_id)


def _save(organization, decision):
    organization.save(
        update_fields=["status", "rejection_reason", "decided_at", "blocked_at"],
    )
    send_after_commit(
        organization_decided, sender=Organization, organization=organization, decision=decision
    )
    return organization


@transaction.atomic
def approve(organization_id):
    """Zatwierdza organizację oczekującą albo odrzuconą (cofnięcie odrzucenia)."""
    organization = _lock(organization_id)
    if organization.status == Organization.Status.APPROVED:
        raise Conflict("Organizacja jest już zatwierdzona.")
    organization.status = Organization.Status.APPROVED
    # Profil zatwierdzonej organizacji jest publiczny, więc stare uzasadnienie musi zniknąć.
    organization.rejection_reason = ""
    organization.decided_at = timezone.now()
    return _save(organization, Decision.APPROVED)


@transaction.atomic
def reject(organization_id, reason):
    organization = _lock(organization_id)
    if organization.status != Organization.Status.PENDING:
        raise Conflict("Odrzucić można tylko organizację oczekującą.")
    organization.status = Organization.Status.REJECTED
    organization.rejection_reason = reason
    organization.decided_at = timezone.now()
    return _save(organization, Decision.REJECTED)


@transaction.atomic
def block(organization_id):
    organization = _lock(organization_id)
    if organization.blocked_at:
        raise Conflict("Organizacja jest już zablokowana.")
    organization.blocked_at = timezone.now()
    return _save(organization, Decision.BLOCKED)


@transaction.atomic
def unblock(organization_id):
    organization = _lock(organization_id)
    if not organization.blocked_at:
        raise Conflict("Organizacja nie jest zablokowana.")
    organization.blocked_at = None
    return _save(organization, Decision.UNBLOCKED)
