from django.db import models
from django.db.models.functions import Lower

DUPLICATE_NAME = "Taka pozycja już jest w słowniku."


def normalize_name(name):
    """Bez spacji na końcach i podwójnych w środku, żeby „Pierwsza  pomoc” nie była nową nazwą."""
    return " ".join(name.split())


class DictionaryEntry(models.Model):
    """Pozycja słownika. Słowniki zmienia tylko administrator."""

    name = models.CharField("nazwa", max_length=100)

    class Meta:
        abstract = True
        ordering = ["name"]
        constraints = [
            # Nazwy „Ekologia” i „ekologia” to ta sama pozycja.
            models.UniqueConstraint(
                Lower("name"),
                name="%(class)s_name_unique",
                violation_error_message=DUPLICATE_NAME,
            )
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        self.name = normalize_name(self.name)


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
