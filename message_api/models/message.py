from django.db import models

from brand_api.models import Channel
from KReachBackend.core.models import TimeStampedModel, UserStampedModel


class Message(TimeStampedModel, UserStampedModel):
    """
    One recipient's message. The row holds everything needed to send it
    again, so recovery never depends on data that lived only in a task.
    """

    class Status(models.TextChoices):
        WAITING = "waiting", "Waiting"
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        CANCELLED = "cancelled", "Cancelled"

    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT, related_name="messages")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    campaign = models.ForeignKey(
        "campaign_api.Campaign", on_delete=models.PROTECT, null=True,
        blank=True, related_name="messages")
    sender = models.ForeignKey(
        "brand_api.SenderAccount", on_delete=models.PROTECT,
        related_name="messages")
    contact = models.ForeignKey(
        "contact_api.Contact", on_delete=models.SET_NULL, null=True,
        blank=True, related_name="messages")
    address = models.CharField(max_length=254, blank=True)
    name = models.CharField(max_length=200, blank=True)
    # Empty for campaign messages: the campaign holds the content.
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    masked = models.BooleanField(default=True)
    # In an email's unsubscribe link. Random, so it never expires.
    token = models.CharField(max_length=40, blank=True, editable=False)
    is_test = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    skip_reason = models.CharField(max_length=30, blank=True)
    error = models.CharField(max_length=500, blank=True)
    provider_message_id = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "message"
        verbose_name_plural = "messages"
        indexes = [
            models.Index(fields=["brand", "channel", "status"]),
            models.Index(fields=["status", "queued_at"]),
            models.Index(fields=["brand", "created_at"]),
            models.Index(fields=["campaign", "status"]),
        ]
        constraints = [
            # Skipped recipients without an address all have it blank.
            models.UniqueConstraint(
                fields=["campaign", "address"],
                condition=models.Q(campaign__isnull=False)
                & ~models.Q(address=""),
                name="message_campaign_address_uniq"),
            models.UniqueConstraint(
                fields=["token"], condition=~models.Q(token=""),
                name="message_token_uniq"),
        ]

    def __str__(self):
        return f"{self.channel} to {self.address}"
