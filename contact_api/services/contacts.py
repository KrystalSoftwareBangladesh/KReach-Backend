from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import NotFound, ValidationError

from brand_api.models import Brand
from contact_api.models import Consent, Contact
from contact_api.services.status import ADDRESS_FIELDS
from KReachBackend.core.addresses import normalize_email, normalize_phone


def lock_brand(brand):
    """
    Contact changes of one brand happen one at a time, so two cannot create
    the same person. `no_key` leaves other inserts for the brand unblocked.
    """
    Brand.objects.select_for_update(no_key=True).get(pk=brand.pk)


def _clean(brand, data, current):
    values = {
        "name": data.get("name", current.name).strip(),
        "phone": data.get("phone", current.phone).strip(),
        "email": data.get("email", current.email).strip(),
    }
    errors = {}
    # An unchanged address is not re-checked: rules may have changed since.
    if values["phone"] and values["phone"] != current.phone:
        try:
            values["phone"], _ = normalize_phone(
                values["phone"], brand.country)
        except ValueError as error:
            errors["phone"] = [str(error)]
    if values["email"] and values["email"] != current.email:
        try:
            values["email"] = normalize_email(values["email"])
        except ValueError as error:
            errors["email"] = [str(error)]
    if errors:
        raise ValidationError(errors)
    if not values["phone"] and not values["email"]:
        raise ValidationError(
            {"phone": ["Enter a phone number or an email address."]})
    others = Contact.objects.filter(
        brand=brand, deleted_at__isnull=True).exclude(pk=current.pk)
    for field, label in (("phone", "number"), ("email", "email address")):
        if values[field] and others.filter(**{field: values[field]}).exists():
            errors[field] = [f"Another contact has this {label}."]
    if errors:
        raise ValidationError(errors)
    return values


def _record_consent(contact, consent, by):
    for channel in consent["channels"]:
        address = getattr(contact, ADDRESS_FIELDS[channel])
        if not address:
            raise ValidationError({"consent": [
                f"There is no address for {channel}."]})
        Consent.objects.get_or_create(
            contact=contact, channel=channel, address=address,
            defaults={
                "source": consent["source"], "confirmed_by": by,
                "confirmed_at": timezone.now()})


@transaction.atomic
def save_contact(*, brand, data, by, contact=None):
    """Create, or change the given contact."""
    lock_brand(brand)
    if contact is None:
        contact = Contact(brand=brand, created_by=by)
    else:
        contact = Contact.objects.filter(
            pk=contact.pk, deleted_at__isnull=True).first()
        if contact is None:
            raise NotFound()
    for field, value in _clean(brand, data, contact).items():
        setattr(contact, field, value)
    contact.updated_by = by
    contact.save()
    if data.get("consent"):
        _record_consent(contact, data["consent"], by)
    return contact


@transaction.atomic
def delete_contact(*, brand, contact):
    """Its do-not-message entries stay; its list places do not."""
    lock_brand(brand)
    contact.memberships.all().delete()
    contact.soft_delete()
