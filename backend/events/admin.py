from django.contrib.gis import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.GISModelAdmin):
    list_display = ["title", "organization", "starts_at", "capacity", "status"]
    list_filter = ["status", "category"]
    search_fields = ["title", "city", "organization__name"]
    autocomplete_fields = ["organization"]
    filter_horizontal = ["required_skills"]
    # Status tylko przez API (/docs), żeby każda zmiana wysłała zdarzenie dla powiadomień i logów.
    readonly_fields = ["status"]
