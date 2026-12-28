from django.contrib import admin

from .models import Category, Skill


@admin.register(Skill, Category)
class DictionaryAdmin(admin.ModelAdmin):
    search_fields = ["name"]

    def has_delete_permission(self, request, obj=None):
        # Usuwanie tylko przez API: panel usunąłby też używaną umiejętność, razem z wpisami
        # w profilach i akcjach.
        return False
