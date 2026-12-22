from organizations.permissions import IsOrganizer


class IsEventOrganizer(IsOrganizer):
    """Zmiany tylko dla organizatora organizacji, do której należy akcja."""

    def has_object_permission(self, request, view, event):
        return super().has_object_permission(request, view, event.organization)
