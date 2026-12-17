from django.contrib import admin

from .models import Signup


@admin.register(Signup)
class SignupAdmin(admin.ModelAdmin):
    list_display = ["event", "volunteer", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["event__title", "volunteer__email"]
    autocomplete_fields = ["event", "volunteer"]
