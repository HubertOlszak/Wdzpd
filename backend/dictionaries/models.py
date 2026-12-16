from django.db import models


class Skill(models.Model):
    """Umiejętność ze słownika: wybiera ją wolontariusz w profilu i organizator w akcji."""

    name = models.CharField("nazwa", max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "umiejętność"
        verbose_name_plural = "umiejętności"

    def __str__(self):
        return self.name
