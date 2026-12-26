from django.conf import settings
from django.db import models

from brand_api.models import Channel
from KReachBackend.core.models import TimeStampedModel


class Consent(TimeStampedModel):
    """
    Permission to message one address. It counts only while the contact still
    has that address.
    """

    contact = models.ForeignKey(
        "contact_api.Contact", on_delete=models.CASCADE,
        related_name="consents")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    address = models.CharField(max_length=254)
    source = models.CharField(max_length=200)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="consents_confirmed")
    confirmed_at = models.DateTimeField()

    class Meta:
        ordering = ["id"]
        verbose_name = "consent"
        verbose_name_plural = "consents"
        constraints = [
            models.UniqueConstraint(
                fields=["contact", "channel", "address"],
                name="consent_uniq"),
        ]
