from django.db import models


class DictionaryEntry(models.Model):
    """Pozycja słownika. Słowniki zmienia tylko administrator."""

    name = models.CharField("nazwa", max_length=100, unique=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name


class Skill(DictionaryEntry):
    """Umiejętność: wybiera ją wolontariusz w profilu i organizator w akcji."""

    class Meta(DictionaryEntry.Meta):
        verbose_name = "umiejętność"
        verbose_name_plural = "umiejętności"


class Category(DictionaryEntry):
    """Rodzaj wolontariatu, np. ekologia albo edukacja."""

    class Meta(DictionaryEntry.Meta):
        verbose_name = "rodzaj wolontariatu"
        verbose_name_plural = "rodzaje wolontariatu"
