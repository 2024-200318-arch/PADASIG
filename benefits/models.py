import re

from django.db import models
from django.db.models.functions import Lower, Trim


class Benefit(models.Model):
    name = models.CharField(max_length=150, unique=True)  # Stable program label; unique avoids duplicate demo programs.
    description = models.TextField(blank=True)  # Program description, not eligibility logic.
    is_active = models.BooleanField(default=True)  # Program administration flag.

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower(Trim("name")),
                name="benefit_name_ci_trim_unique",
            ),
        ]

    def save(self, *args, **kwargs):
        self.name = re.sub(r"\s+", " ", self.name or "").strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
