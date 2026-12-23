from events.permissions import IsEventOrganizer


class IsSignupOrganizer(IsEventOrganizer):
    """Decyzje tylko dla organizatora organizacji, do której należy akcja."""

    def has_object_permission(self, request, view, signup):
        return super().has_object_permission(request, view, signup.event)
