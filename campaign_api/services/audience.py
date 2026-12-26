"""Who a campaign goes to, and who is skipped and why."""
from brand_api.models import Channel
from campaign_api.models import Campaign
from contact_api.models import Consent, Contact, Suppression

NO_ADDRESS = "no_address"
NO_CONSENT = "no_consent"
SUPPRESSED = "suppressed"


def contacts_of(campaign):
    contacts = Contact.objects.filter(
        brand=campaign.brand_id, deleted_at__isnull=True)
    if campaign.audience == Campaign.Audience.LISTS:
        contacts = contacts.filter(memberships__contact_list__in=(
            campaign.lists.filter(deleted_at__isnull=True))).distinct()
    elif campaign.audience == Campaign.Audience.CONTACTS:
        contacts = contacts.filter(pk__in=campaign.contacts.all())
    return contacts.order_by("pk")


def resolve(campaign):
    """
    Yield (contact_id, name, address, skip_reason). A brand's contacts have
    unique numbers and emails, so there is one row per address.
    """
    field = "phone" if campaign.channel == Channel.SMS else "email"
    consented = set(Consent.objects.filter(
        contact__brand=campaign.brand_id, channel=campaign.channel,
    ).values_list("contact_id", "address"))
    suppressed = set(Suppression.objects.filter(
        brand=campaign.brand_id, channel=campaign.channel,
        removed_at__isnull=True).values_list("address", flat=True))
    rows = contacts_of(campaign).values_list("pk", "name", field)
    for contact_id, name, address in rows.iterator():
        if not address:
            reason = NO_ADDRESS
        elif address in suppressed:
            reason = SUPPRESSED
        elif (contact_id, address) not in consented:
            reason = NO_CONSENT
        else:
            reason = ""
        yield contact_id, name, address, reason


def summarise(campaign):
    counts = {"sendable": 0, NO_ADDRESS: 0, NO_CONSENT: 0, SUPPRESSED: 0}
    for *_, reason in resolve(campaign):
        counts[reason or "sendable"] += 1
    return {"total": sum(counts.values()), **counts}
