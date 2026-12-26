"""Counts for a brand. Each matches the list it links to."""
from django.db.models import Count

from brand_api.models import Channel
from campaign_api.models import Campaign
from campaign_api.services.lifecycle import is_stalled
from contact_api.models import Contact, ContactList, Suppression
from message_api.models import Message
from message_api.services.periods import period_start


def _counts(queryset, keys):
    found = dict(
        queryset.order_by().values_list("status").annotate(n=Count("pk")))
    return {key: found.get(key, 0) for key in keys}


def _channel(brand, channel, since):
    messages = Message.objects.filter(brand=brand, channel=channel)
    unsubscribed = Suppression.objects.filter(
        brand=brand, channel=channel,
        reason=Suppression.Reason.UNSUBSCRIBE)
    if since:
        messages = messages.filter(created_at__gte=since)
        unsubscribed = unsubscribed.filter(created_at__gte=since)
    counts = _counts(messages, Message.Status.values)
    finished = counts["sent"] + counts["failed"]
    campaigns = Campaign.objects.filter(brand=brand, channel=channel)
    unfinished = campaigns.filter(
        status__in=(Campaign.Status.SCHEDULED, Campaign.Status.SENDING))
    return {
        "messages": counts,
        "failure_rate": (
            round(counts["failed"] / finished, 4) if finished else None),
        "campaigns": _counts(campaigns, Campaign.Status.values),
        "stalled": sum(is_stalled(campaign) for campaign in unfinished),
        "unsubscribed": unsubscribed.count(),
        "do_not_message": Suppression.objects.filter(
            brand=brand, channel=channel, removed_at__isnull=True).count(),
    }


def summarise(brand, period):
    since = period_start(brand, period)
    return {
        "period": period,
        "contacts": Contact.objects.filter(
            brand=brand, deleted_at__isnull=True).count(),
        "lists": ContactList.objects.filter(
            brand=brand, deleted_at__isnull=True).count(),
        **{channel: _channel(brand, channel, since)
           for channel in Channel.values},
    }
