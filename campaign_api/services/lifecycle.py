"""
Sending, cancelling and the dispatcher. "Send now" is a campaign scheduled
for now, so the dispatcher is the only way one starts. It and cancel lock the
campaign row, so they never act at once.
"""
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from campaign_api.models import Campaign
from campaign_api.services.audience import resolve
from message_api.models import Message
from message_api.services import sending
from message_api.services.testing import check_sender
from template_api.services.content import clean_content

logger = logging.getLogger(__name__)
Status = Campaign.Status

STALLED_AFTER = timedelta(minutes=5)
PAST_SLACK = timedelta(minutes=1)


def _locked(campaign):
    return Campaign.objects.select_for_update().get(pk=campaign.pk)


def _check_ready(campaign):
    if campaign.sender.deleted_at:
        raise ValidationError(
            {"sender_id": ["The sender of this campaign was deleted."]})
    check_sender(campaign.sender, campaign.masked)
    clean_content(campaign.channel, campaign.subject, campaign.body)


@transaction.atomic
def send(campaign, *, at, by):
    """Schedule for `at`, or now. Returns (campaign, quiet-hours warning)."""
    campaign = _locked(campaign)
    if campaign.status not in Campaign.EDITABLE:
        raise ValidationError(
            {"non_field_errors": ["This campaign has already started."]})
    now = timezone.now()
    if at and at < now - PAST_SLACK:
        raise ValidationError(
            {"scheduled_at": ["Choose a time that has not passed."]})
    _check_ready(campaign)
    if not any(not reason for *_, reason in resolve(campaign)):
        raise ValidationError({"non_field_errors": [
            "No one in this audience can be messaged."]})
    campaign.status = Status.SCHEDULED
    campaign.scheduled_at = at or now
    campaign.updated_by = by
    campaign.save()
    warning = sending.quiet_hours_warning(
        campaign.brand, campaign.scheduled_at)
    return campaign, warning


@transaction.atomic
def cancel(campaign, *, by):
    campaign = _locked(campaign)
    if campaign.status not in (Status.SCHEDULED, Status.SENDING):
        raise ValidationError({"non_field_errors": [
            "Only a scheduled or sending campaign can be cancelled."]})
    now = timezone.now()
    campaign.status = Status.CANCELLED
    campaign.cancelled_at = now
    campaign.updated_by = by
    campaign.save()
    campaign.messages.filter(
        status__in=(Message.Status.WAITING, Message.Status.QUEUED),
    ).update(status=Message.Status.CANCELLED,
             skip_reason="campaign_cancelled", updated_at=now)
    return campaign


def _start(campaign, now):
    """Record every recipient, sendable or not."""
    _check_ready(campaign)
    Message.objects.bulk_create([
        Message(
            brand_id=campaign.brand_id, channel=campaign.channel,
            sender_id=campaign.sender_id, campaign=campaign,
            contact_id=contact_id, name=name, address=address,
            masked=campaign.masked,
            status=(Message.Status.SKIPPED if reason
                    else Message.Status.WAITING),
            skip_reason=reason)
        for contact_id, name, address, reason in resolve(campaign)
    ], batch_size=1000)
    campaign.status = Status.SENDING
    campaign.started_at = now
    campaign.next_batch_at = now


OPEN = (
    Message.Status.WAITING, Message.Status.QUEUED, Message.Status.SENDING)


def _complete_if_done(campaign, now):
    if not campaign.messages.filter(status__in=OPEN).exists():
        campaign.status = Status.COMPLETED
        campaign.completed_at = now
        campaign.next_batch_at = None


def _release(campaign, now):
    """Queue the next batch, once the last one has left the queue."""
    Messages = Message.Status
    messages = campaign.messages
    campaign.next_batch_at = now + timedelta(
        seconds=campaign.batch_gap_seconds)
    if messages.filter(status=Messages.QUEUED).exists():
        return
    ids = list(messages.filter(status=Messages.WAITING).order_by(
        "pk").values_list("pk", flat=True)[:campaign.batch_size])
    if ids:
        messages.filter(pk__in=ids).update(
            status=Messages.QUEUED, queued_at=now, updated_at=now)
        campaign.released_at = now
        sending.queue_on_commit(ids)


def _advance(campaign_id):
    with transaction.atomic():
        campaign = Campaign.objects.select_for_update(
            skip_locked=True, of=("self",),
        ).select_related("brand", "sender").filter(pk=campaign_id).first()
        if campaign is None:
            return
        now = timezone.now()
        if not campaign.brand.is_active:
            return
        if (campaign.status == Status.SCHEDULED
                and campaign.scheduled_at <= now):
            _start(campaign, now)
        if (campaign.status == Status.SENDING
                and campaign.next_batch_at <= now):
            _release(campaign, now)
        if campaign.status == Status.SENDING:
            _complete_if_done(campaign, now)
        campaign.save()


def dispatch():
    """One tick. A campaign that fails does not stop the others."""
    now = timezone.now()
    due = list(Campaign.objects.filter(
        status=Status.SCHEDULED, scheduled_at__lte=now,
    ).values_list("pk", flat=True))
    due += Campaign.objects.filter(
        status=Status.SENDING, next_batch_at__lte=now,
    ).values_list("pk", flat=True)
    # The last message is done: no need to wait for the next batch.
    due += Campaign.objects.filter(
        status=Status.SENDING, next_batch_at__gt=now,
    ).exclude(messages__status__in=OPEN).values_list("pk", flat=True)
    for campaign_id in due:
        try:
            _advance(campaign_id)
        except Exception:
            logger.exception("Campaign %s could not advance", campaign_id)


def is_stalled(campaign):
    """
    The scheduler is overdue, or queued messages are not being picked up by
    any worker.
    """
    limit = timezone.now() - STALLED_AFTER
    if campaign.status == Status.SCHEDULED:
        return campaign.scheduled_at < limit
    if campaign.status != Status.SENDING:
        return False
    if campaign.next_batch_at and campaign.next_batch_at < limit:
        return True
    if not campaign.released_at or campaign.released_at > limit:
        return False
    queued = campaign.messages.filter(status=Message.Status.QUEUED)
    return queued.exists() and not campaign.messages.filter(
        claimed_at__gte=limit).exists()
