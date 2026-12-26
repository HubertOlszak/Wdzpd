from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import (
    AdminPasswordChangeForm,
    AdminUserCreationForm,
    UserChangeForm,
)
from django.contrib.gis import admin
from django.core.exceptions import ValidationError
from rest_framework.throttling import SimpleRateThrottle

from . import services
from .models import User


class LoginThrottle(SimpleRateThrottle):
    """Ten sam licznik co przy logowaniu przez API, więc panel nie daje dodatkowych prób."""

    scope = "dj_rest_auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginForm(AdminAuthenticationForm):
    def clean(self):
        # Przed sprawdzeniem hasła: po przekroczeniu limitu nie działa też poprawne.
        if not LoginThrottle().allow_request(self.request, view=None):
            raise ValidationError("Za dużo prób logowania. Spróbuj ponownie za minutę.")
        return super().clean()


admin.site.login_form = LoginForm


class UserCreationForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ["email"]


class UserEditForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


class PasswordForm(AdminPasswordChangeForm):
    """Hasło ustawione w panelu kończy sesje konta tak samo jak reset hasła."""

    def save(self, commit=True):
        usable = self.cleaned_data["set_usable_password"]
        services.set_password(self.user, self.cleaned_data["password1"] if usable else None)
        return self.user


@admin.register(User)
class UserAdmin(DjangoUserAdmin, admin.GISModelAdmin):
    form = UserEditForm
    add_form = UserCreationForm
    change_password_form = PasswordForm
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_active", "is_staff"]
    search_fields = ["email", "first_name", "last_name"]
    filter_horizontal = ["skills", "categories", "groups", "user_permissions"]
    # Blokada i rola tylko przez API (/docs), bo tam unieważniają tokeny i wysyłają zdarzenie.
    readonly_fields = ["is_active", "is_staff", "deleted_at"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Dane osobowe", {"fields": ["first_name", "last_name"]}),
        (
            "Profil wolontariusza",
            {"fields": ["city", "location", "search_radius_km", "skills", "categories"]},
        ),
        ("Zgody", {"fields": ["terms_accepted_at", "location_consent"]}),
        (
            "Uprawnienia",
            {"fields": ["is_active", "is_staff", "is_superuser", "groups", "user_permissions"]},
        ),
        ("Daty", {"fields": ["last_login", "date_joined", "deleted_at"]}),
    ]
    add_fieldsets = [
        (None, {"classes": ["wide"], "fields": ["email", "password1", "password2"]}),
    ]
