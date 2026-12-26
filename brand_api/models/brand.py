from zoneinfo import ZoneInfo

from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify

from KReachBackend.core.addresses import validate_region
from KReachBackend.core.models import (
    SoftDeleteModel,
    TimeStampedModel,
    UserStampedModel,
)


class Brand(TimeStampedModel, UserStampedModel, SoftDeleteModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Dhaka")
    country = models.CharField(
        max_length=2, default="BD",
        help_text="Used to read local phone numbers.",
        validators=[validate_region])
    accent_color = models.CharField(
        max_length=7, blank=True,
        validators=[RegexValidator(
            r"^#[0-9A-Fa-f]{6}$", "Use the form #RRGGBB.")])

    class Meta:
        ordering = ["name", "id"]
        verbose_name = "brand"
        verbose_name_plural = "brands"

    def __str__(self):
        return self.name

    @property
    def zone(self):
        return ZoneInfo(self.timezone)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        base = slugify(self.name)[:100] or "brand"
        slug, number = base, 2
        while Brand.objects.filter(slug=slug).exists():
            slug, number = f"{base}-{number}", number + 1
        return slug
