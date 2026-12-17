from django.contrib import admin

from .models import Category, Skill


@admin.register(Skill, Category)
class DictionaryAdmin(admin.ModelAdmin):
    search_fields = ["name"]
