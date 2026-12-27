"""
Unsubscribe links. The token is random and kept on the message, so a link
never expires and survives a change of SECRET_KEY.
"""
import html
import secrets

from django.conf import settings

from contact_api.models import Suppression
from message_api.models import Message


def missing_urls():
    return [
        name for name in ("PUBLIC_WEB_URL", "PUBLIC_API_URL")
        if not getattr(settings, name)]


def with_unsubscribe(message, content):
    """Save the token first, then add the link and the one-click address."""
    if not message.token:
        message.token = secrets.token_urlsafe(24)
        Message.objects.filter(pk=message.pk).update(token=message.token)
    link = f"{settings.PUBLIC_WEB_URL}/unsubscribe/{message.token}"
    footer = (
        '<p style="font-size:12px;color:#666666;text-align:center">'
        f'<a href="{html.escape(link)}">Unsubscribe</a> from '
        f"{html.escape(message.brand.name)} emails</p>")
    return content.__class__(**{
        **content.__dict__,
        "body": content.body + footer,
        "unsubscribe_url": link,
        "one_click_url": (
            f"{settings.PUBLIC_API_URL}/api/v1/public/unsubscribe/"
            f"{message.token}/"),
    })


def find(token):
    return Message.objects.select_related("brand").filter(token=token).first()


def is_unsubscribed(message):
    return Suppression.objects.filter(
        brand=message.brand_id, channel=message.channel,
        address=message.address, removed_at__isnull=True).exists()


def unsubscribe(message):
    """This channel of this brand only. Safe to repeat."""
    Suppression.objects.get_or_create(
        brand=message.brand, channel=message.channel,
        address=message.address, removed_at=None,
        defaults={"reason": Suppression.Reason.UNSUBSCRIBE})


def masked_address(address):
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}"
