from django.db import models

from KReachBackend.core.models import (
    SoftDeleteModel,
    TimeStampedModel,
    UserStampedModel,
)


class Contact(TimeStampedModel, UserStampedModel, SoftDeleteModel):
    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT, related_name="contacts")
    name = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=16, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "contact"
        verbose_name_plural = "contacts"
        constraints = [
            models.UniqueConstraint(
                fields=["brand", "phone"],
                condition=models.Q(deleted_at__isnull=True)
                & ~models.Q(phone=""),
                name="contact_phone_uniq"),
            models.UniqueConstraint(
                fields=["brand", "email"],
                condition=models.Q(deleted_at__isnull=True)
                & ~models.Q(email=""),
                name="contact_email_uniq"),
            models.CheckConstraint(
                condition=~models.Q(phone="", email=""),
                name="contact_has_address"),
        ]

    def __str__(self):
        return self.name or self.phone or self.email
