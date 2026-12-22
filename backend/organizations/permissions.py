from rest_framework.permissions import BasePermission


class IsOrganizer(BasePermission):
    """Zmiany tylko dla organizatora tej organizacji i tylko dopóki nie jest zablokowana."""

    message = "Tylko organizator tej organizacji może to zrobić."

    def has_object_permission(self, request, view, organization):
        if not organization.membership_set.filter(user=request.user).exists():
            return False
        if organization.blocked_at:
            self.message = "Organizacja jest zablokowana przez administratora."
            return False
        return True
