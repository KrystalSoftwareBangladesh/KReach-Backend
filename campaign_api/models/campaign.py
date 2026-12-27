from django.db import models

from brand_api.models import Channel
from KReachBackend.core.models import TimeStampedModel, UserStampedModel


class Campaign(TimeStampedModel, UserStampedModel):
    """Keeps its own copy of the content, so template edits never reach it."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        SENDING = "sending", "Sending"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Audience(models.TextChoices):
        ALL = "all", "All contacts"
        LISTS = "lists", "Chosen lists"
        CONTACTS = "contacts", "Chosen contacts"

    EDITABLE = (Status.DRAFT, Status.SCHEDULED)
    UNFINISHED = (Status.DRAFT, Status.SCHEDULED, Status.SENDING)

    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT, related_name="campaigns")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    name = models.CharField(max_length=100)
    sender = models.ForeignKey(
        "brand_api.SenderAccount", on_delete=models.PROTECT,
        related_name="campaigns")
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    masked = models.BooleanField(default=True)
    audience = models.CharField(
        max_length=10, choices=Audience.choices, default=Audience.ALL)
    lists = models.ManyToManyField(
        "contact_api.ContactList", related_name="campaigns", blank=True)
    contacts = models.ManyToManyField(
        "contact_api.Contact", related_name="campaigns", blank=True)
    batch_size = models.PositiveIntegerField(default=100)
    batch_gap_seconds = models.PositiveIntegerField(default=60)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.DRAFT)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    next_batch_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "campaign"
        verbose_name_plural = "campaigns"
        indexes = [
            models.Index(fields=["brand", "channel", "status"]),
            models.Index(fields=["status", "next_batch_at"]),
        ]

    def __str__(self):
        return self.name
