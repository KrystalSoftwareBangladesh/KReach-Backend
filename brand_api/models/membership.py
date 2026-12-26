from django.conf import settings
from django.db import models

from KReachBackend.core.models import TimeStampedModel, UserStampedModel


class Role(models.IntegerChoices):
    """Higher values include everything the lower ones may do."""

    VIEWER = 10, "Viewer"
    EDITOR = 20, "Editor"
    SENDER = 30, "Sender"
    ADMIN = 40, "Admin"


class BrandMembership(TimeStampedModel, UserStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="brand_memberships")
    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT,
        related_name="memberships")
    role = models.PositiveSmallIntegerField(choices=Role.choices)

    class Meta:
        ordering = ["id"]
        verbose_name = "brand membership"
        verbose_name_plural = "brand memberships"
        constraints = [
            models.UniqueConstraint(
                fields=["brand", "user"], name="brand_member_uniq"),
        ]

    def __str__(self):
        return f"{self.user} ({self.get_role_display()}) in {self.brand}"
