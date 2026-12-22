from django.contrib import admin
from django.db import models

from .models import Membership, Organization


class MembershipInline(admin.TabularInline):
    model = Membership
    autocomplete_fields = ["user"]
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "status", "blocked_at", "created_at"]
    list_filter = ["status"]
    search_fields = ["name", "city", "nip", "krs"]
    # Decyzje tylko przez API (/docs), żeby każda wysłała zdarzenie dla powiadomień i logów.
    readonly_fields = ["status", "rejection_reason", "decided_at", "blocked_at"]
    inlines = [MembershipInline]
    # Adres WWW wpisany bez schematu dostaje https:// (tak będzie domyślnie w Django 6).
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
