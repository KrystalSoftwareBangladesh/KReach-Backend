"""
After a restore: cancel everything not yet sent, so nothing goes out twice.
Run with `python manage.py shell < deploy/cancel_unsent.py`.
"""
from django.utils import timezone

from campaign_api.models import Campaign
from message_api.models import Message

now = timezone.now()
print("Campaigns cancelled:", Campaign.objects.filter(
    status__in=["scheduled", "sending"],
).update(status="cancelled", cancelled_at=now, updated_at=now))
print("Messages cancelled:", Message.objects.filter(
    status__in=["waiting", "queued", "sending"],
).update(status="cancelled", skip_reason="campaign_cancelled", updated_at=now))
