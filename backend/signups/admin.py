from django.contrib import admin

from .models import Signup


@admin.register(Signup)
class SignupAdmin(admin.ModelAdmin):
    """Tylko podgląd. Zapis i wycofanie idą przez API (/docs), bo pilnuje ono limitu i kolejności
    listy rezerwowej, a każda zmiana wysyła zdarzenie dla powiadomień i logów."""

    list_display = ["event", "volunteer", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["event__title", "volunteer__email"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
