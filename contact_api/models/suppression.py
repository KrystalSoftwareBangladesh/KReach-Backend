from django.conf import settings
from django.db import models

from brand_api.models import Channel
from KReachBackend.core.models import TimeStampedModel, UserStampedModel


class Suppression(TimeStampedModel, UserStampedModel):
    """
    An address a brand must not message. It names the address, not a contact,
    so it outlives the contact. Removed entries stay as history.
    """

    class Reason(models.TextChoices):
        MANUAL = "manual", "Added by staff"
        UNSUBSCRIBE = "unsubscribe", "Unsubscribed"
        BOUNCE = "bounce", "Bounced"

    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT,
        related_name="suppressions")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    address = models.CharField(max_length=254)
    reason = models.CharField(
        max_length=20, choices=Reason.choices, default=Reason.MANUAL)
    note = models.CharField(max_length=200, blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        blank=True, related_name="suppressions_removed")
    removal_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "do not message entry"
        verbose_name_plural = "do not message entries"
        constraints = [
            models.UniqueConstraint(
                fields=["brand", "channel", "address"],
                condition=models.Q(removed_at__isnull=True),
                name="suppression_active_uniq"),
        ]
