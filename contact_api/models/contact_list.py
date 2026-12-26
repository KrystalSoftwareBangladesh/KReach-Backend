from django.db import models
from django.db.models.functions import Lower

from KReachBackend.core.models import (
    SoftDeleteModel,
    TimeStampedModel,
    UserStampedModel,
)


class ContactList(TimeStampedModel, UserStampedModel, SoftDeleteModel):
    brand = models.ForeignKey(
        "brand_api.Brand", on_delete=models.PROTECT,
        related_name="contact_lists")
    name = models.CharField(max_length=100)
    contacts = models.ManyToManyField(
        "contact_api.Contact", through="contact_api.ContactListMember",
        related_name="lists", blank=True)

    class Meta:
        ordering = ["name", "id"]
        verbose_name = "contact list"
        verbose_name_plural = "contact lists"
        constraints = [
            models.UniqueConstraint(
                "brand", Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="contact_list_name_uniq"),
        ]

    def __str__(self):
        return self.name


class ContactListMember(TimeStampedModel):
    contact_list = models.ForeignKey(
        ContactList, on_delete=models.CASCADE, related_name="members")
    contact = models.ForeignKey(
        "contact_api.Contact", on_delete=models.CASCADE,
        related_name="memberships")

    class Meta:
        ordering = ["id"]
        verbose_name = "contact list member"
        verbose_name_plural = "contact list members"
        constraints = [
            models.UniqueConstraint(
                fields=["contact_list", "contact"],
                name="contact_list_member_uniq"),
        ]
