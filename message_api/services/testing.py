"""A test send: to one address, without consent but never a suppressed one."""
from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from brand_api.models import Channel
from contact_api.models import Suppression
from KReachBackend.core.addresses import normalize_email, normalize_phone
from message_api.models import Message
from message_api.providers import sendable
from message_api.services.sending import queue_on_commit
from message_api.services.unsubscribe import missing_urls
from template_api.services.content import clean_content


def check_sender(sender, masked=True):
    """Raise unless the sender can send this way."""
    if not sendable(sender):
        raise ValidationError(
            {"sender_id": ["This sender cannot send yet."]})
    if sender.channel == Channel.EMAIL and missing_urls():
        raise ValidationError({"sender_id": [
            "Email needs " + " and ".join(missing_urls())
            + " set on the server."]})
    if sender.provider == "songbird":
        key = "masked_sender_id" if masked else "non_masked_sender_id"
        if not sender.config.get(key):
            raise ValidationError({"masked": [
                "This sender has no sender value for that option."]})


@transaction.atomic
def send_test(*, brand, sender, to, subject, body, masked, by):
    check_sender(sender, masked)
    try:
        if sender.channel == Channel.SMS:
            address, _ = normalize_phone(to, brand.country)
        else:
            address = normalize_email(to)
    except ValueError as error:
        raise ValidationError({"to": [str(error)]})
    if Suppression.objects.filter(
            brand=brand, channel=sender.channel, address=address,
            removed_at__isnull=True).exists():
        raise ValidationError(
            {"to": ["This address is on the do not message list."]})
    subject, body = clean_content(sender.channel, subject, body)
    message = Message.objects.create(
        brand=brand, channel=sender.channel, sender=sender, address=address,
        subject=subject, body=body, masked=masked, is_test=True,
        queued_at=timezone.now(), created_by=by, updated_by=by)
    queue_on_commit([message.pk])
    return message
