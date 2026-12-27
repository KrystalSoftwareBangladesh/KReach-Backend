from django.db import models
from django.db.models.functions import Lower

from brand_api.models import Channel
from KReachBackend.core.models import (
    SoftDeleteModel,
    TimeStampedModel,
    UserStampedModel,
)


class Template(TimeStampedModel, UserStampedModel, SoftDeleteModel):
    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT, related_name="templates")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    name = models.CharField(max_length=100)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()

    class Meta:
        ordering = ["name", "id"]
        verbose_name = "template"
        verbose_name_plural = "templates"
        constraints = [
            models.UniqueConstraint(
                "brand", "channel", Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="template_name_uniq"),
        ]

    def __str__(self):
        return self.name
