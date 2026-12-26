from django.db import models
from django.db.models.functions import Lower

from KReachBackend.core import encryption
from KReachBackend.core.models import (
    SoftDeleteModel,
    TimeStampedModel,
    UserStampedModel,
)


class Channel(models.TextChoices):
    SMS = "sms", "SMS"
    EMAIL = "email", "Email"


class SenderAccount(TimeStampedModel, UserStampedModel, SoftDeleteModel):
    """How one brand sends on one channel."""

    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT,
        related_name="sender_accounts")
    name = models.CharField(max_length=100)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    provider = models.CharField(max_length=30)
    config = models.JSONField(default=dict, blank=True)
    credentials_encrypted = models.TextField(blank=True, editable=False)
    rate_limit_per_minute = models.PositiveIntegerField(default=60)

    class Meta:
        ordering = ["channel", "name", "id"]
        verbose_name = "sender account"
        verbose_name_plural = "sender accounts"
        constraints = [
            models.UniqueConstraint(
                "brand", Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="sender_account_name_uniq"),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_channel_display()})"

    def get_credentials(self):
        return encryption.decrypt(self.credentials_encrypted)

    def set_credentials(self, values):
        self.credentials_encrypted = (
            encryption.encrypt(values) if values else "")
