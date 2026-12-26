"""Whether a contact may be messaged, worked out in the database."""
from django.db.models import Case, CharField, Exists, OuterRef, Value, When

from brand_api.models import Channel
from contact_api.models import Consent, Suppression

ADDRESS_FIELDS = {Channel.SMS: "phone", Channel.EMAIL: "email"}
STATUSES = ("ok", "no_consent", "suppressed", "no_address")


def _status(channel, field):
    suppressed = Suppression.objects.filter(
        brand=OuterRef("brand"), channel=channel, address=OuterRef(field),
        removed_at__isnull=True)
    consented = Consent.objects.filter(
        contact=OuterRef("pk"), channel=channel, address=OuterRef(field))
    return Case(
        When(**{field: ""}, then=Value("no_address")),
        When(Exists(suppressed), then=Value("suppressed")),
        When(Exists(consented), then=Value("ok")),
        default=Value("no_consent"), output_field=CharField())


def with_status(contacts):
    """Adds `sms_status` and `email_status`."""
    return contacts.annotate(**{
        f"{channel}_status": _status(channel, field)
        for channel, field in ADDRESS_FIELDS.items()})
