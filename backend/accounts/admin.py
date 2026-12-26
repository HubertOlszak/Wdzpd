from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.gis import admin

from .models import User


class UserCreationForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ["email"]


class UserEditForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(DjangoUserAdmin, admin.GISModelAdmin):
    form = UserEditForm
    add_form = UserCreationForm
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_active", "is_staff"]
    search_fields = ["email", "first_name", "last_name"]
    filter_horizontal = ["skills", "categories", "groups", "user_permissions"]
    # Blokada i rola tylko przez API (/docs), bo tam unieważniają tokeny i wysyłają zdarzenie.
    readonly_fields = ["is_active", "is_staff"]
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
        ("Daty", {"fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [
        (None, {"classes": ["wide"], "fields": ["email", "password1", "password2"]}),
    ]
