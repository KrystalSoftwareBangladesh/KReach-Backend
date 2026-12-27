"""
The message pipeline. A message is claimed with one conditional update, so
duplicate tasks cannot send twice. It is retried only when the provider
certainly did not take it.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from brand_api.models import Channel
from contact_api.models import Consent, Suppression
from message_api.models import Message
from message_api.providers import get_provider, SendError
from message_api.services.rendering import outgoing
from message_api.services.unsubscribe import missing_urls, with_unsubscribe

logger = logging.getLogger(__name__)
Status = Message.Status

MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(seconds=60)
# Longer than the send task's hard time limit.
STALE_SENDING = timedelta(minutes=10)
STALE_QUEUED = timedelta(minutes=5)
RECOVER_BATCH = 500


def enqueue(message_ids, countdown=None):
    """
    Hand messages to the workers. If the broker is down they stay QUEUED and
    the recovery job picks them up, so the caller never fails.
    """
    from message_api.tasks import send_message

    try:
        for message_id in message_ids:
            send_message.apply_async(
                args=[message_id], countdown=countdown, retry=False)
    except Exception:
        logger.warning("Could not queue messages; recovery will retry.",
                       exc_info=True)


def queue_on_commit(message_ids):
    ids = list(message_ids)
    transaction.on_commit(lambda: enqueue(ids))


def _finish(message_id, **values):
    """Only the worker that claimed the message writes its result."""
    Message.objects.filter(pk=message_id, status=Status.SENDING).update(
        updated_at=timezone.now(), **values)


def _over_limit(sender):
    """Count this send against the sender's messages per minute."""
    key = f"rate:{sender.pk}:{int(timezone.now().timestamp() // 60)}"
    cache.add(key, 0, 120)
    return cache.incr(key) > sender.rate_limit_per_minute


def block_reason(message):
    """(status, reason) if the message must not go out now, else None."""
    campaign = message.campaign
    if campaign and campaign.status != "sending":
        return Status.CANCELLED, "campaign_cancelled"
    if not message.brand.is_active or message.sender.deleted_at:
        return Status.CANCELLED, "sender_unavailable"
    if Suppression.objects.filter(
            brand=message.brand_id, channel=message.channel,
            address=message.address, removed_at__isnull=True).exists():
        return Status.SKIPPED, "suppressed"
    if not message.is_test and not Consent.objects.filter(
            contact=message.contact_id, channel=message.channel,
            address=message.address, contact__deleted_at__isnull=True
    ).exists():
        return Status.SKIPPED, "no_consent"
    return None


def process(message_id):
    now = timezone.now()
    due = Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)
    waiting = Message.objects.filter(due, pk=message_id, status=Status.QUEUED)
    message = waiting.select_related("brand", "sender", "campaign").first()
    if message is None:
        return
    if _over_limit(message.sender):
        later = now + timedelta(seconds=60 - now.second)
        waiting.update(next_attempt_at=later, queued_at=later)
        enqueue([message_id], countdown=60 - now.second)
        return
    if not waiting.update(
            status=Status.SENDING, claimed_at=now, updated_at=now):
        return

    try:
        message = Message.objects.select_related(
            "brand", "sender", "campaign").get(pk=message_id)
        blocked = block_reason(message)
        if blocked:
            _finish(message_id, status=blocked[0], skip_reason=blocked[1])
            return
        provider = get_provider(message.sender)
        content = outgoing(message)
        if message.channel == Channel.EMAIL:
            if missing_urls():
                _finish(message_id, status=Status.FAILED,
                        error="The server's public addresses are not set.")
                return
            content = with_unsubscribe(message, content)
    except Exception:
        logger.exception("Could not prepare message %s", message_id)
        _finish(message_id, status=Status.FAILED,
                error="The message could not be prepared.")
        return

    try:
        provider_id = provider.send(content)
    except SendError as error:
        _failed(message, error)
    except Exception:
        logger.exception("Provider error on message %s", message_id)
        _finish(message_id, status=Status.FAILED,
                error="Unexpected error. The message may have been sent.")
    else:
        _finish(message_id, status=Status.SENT, sent_at=timezone.now(),
                provider_message_id=provider_id[:200], error="")


def _failed(message, error):
    attempts = message.attempts + 1
    detail = str(error)[:500]
    if message.campaign and Message.objects.filter(
            pk=message.pk, campaign__status="cancelled").exists():
        _finish(message.pk, status=Status.CANCELLED, attempts=attempts,
                skip_reason="campaign_cancelled", error=detail)
        return
    if not error.retry_safe or attempts >= MAX_ATTEMPTS:
        _finish(message.pk, status=Status.FAILED, attempts=attempts,
                error=detail)
        return
    later = timezone.now() + RETRY_AFTER * attempts
    _finish(message.pk, status=Status.QUEUED, attempts=attempts, error=detail,
            next_attempt_at=later, queued_at=later)
    enqueue([message.pk], countdown=(RETRY_AFTER * attempts).seconds)


def recover():
    """Queue lost messages again; never resend one that may have gone."""
    now = timezone.now()
    Message.objects.filter(
        status=Status.SENDING, claimed_at__lt=now - STALE_SENDING,
    ).update(
        status=Status.FAILED, updated_at=now,
        error="Sending was interrupted. The message may have been sent.")
    ids = list(Message.objects.filter(
        status=Status.QUEUED, queued_at__lt=now - STALE_QUEUED,
    ).order_by("queued_at").values_list("pk", flat=True)[:RECOVER_BATCH])
    Message.objects.filter(pk__in=ids, status=Status.QUEUED).update(
        queued_at=now)
    enqueue(ids)
    return len(ids)


def quiet_hours_warning(brand, moment):
    local = moment.astimezone(brand.zone)
    start, end = settings.QUIET_HOURS
    if local.hour >= start or local.hour < end:
        return (f"This is {local:%H:%M} for the brand, inside quiet hours "
                f"({start}:00 to {end}:00).")
    return ""
