import re

from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from brand_api.models import Channel
from contact_api.models import Suppression
from contact_api.services.contacts import lock_brand
from contact_api.services.importing import find_columns
from KReachBackend.core.addresses import normalize_email, normalize_phone

ADDRESS_LIKE = re.compile(r"[0-9@]")
SHOWN_INVALID = 100
BATCH = 1000


def _cells(rows):
    """
    (line, address cells) for each row. With a header row only the phone and
    email columns are read. Without one, plain names beside a good address are
    ignored, but anything with a digit or `@` must be valid.
    """
    columns = find_columns(rows) if rows else None
    for line, cells in rows[1 if columns else 0:]:
        if columns:
            picked = [
                cells[columns[key]] for key in ("phone", "email")
                if key in columns and columns[key] < len(cells)]
            yield line, [cell for cell in picked if cell]
        else:
            filled = [cell for cell in cells if cell]
            addresses = [cell for cell in filled if ADDRESS_LIKE.search(cell)]
            yield line, addresses or filled


@transaction.atomic
def add_entries(*, brand, rows, note, by, add_leading_zero=False):
    """Anything containing `@` is an email address, else a phone number."""
    lock_brand(brand)
    wanted, invalid = {}, []
    for line, cells in _cells(rows):
        for cell in cells:
            try:
                if "@" in cell:
                    key = (Channel.EMAIL, normalize_email(cell))
                else:
                    number, _ = normalize_phone(
                        cell, brand.country,
                        add_leading_zero=add_leading_zero)
                    key = (Channel.SMS, number)
            except ValueError as error:
                invalid.append({"line": line, "message": str(error)})
                continue
            wanted.setdefault(key)
    if not wanted and not invalid:
        raise ValidationError(
            {"addresses": ["Enter at least one number or email address."]})

    keys, existing = list(wanted), set()
    for start in range(0, len(keys), BATCH):
        existing.update(Suppression.objects.filter(
            brand=brand, removed_at__isnull=True,
            address__in=[address for _, address in keys[start:start + BATCH]],
        ).values_list("channel", "address"))
    new = [
        Suppression(
            brand=brand, channel=channel, address=address, note=note,
            created_by=by, updated_by=by)
        for channel, address in keys if (channel, address) not in existing]
    Suppression.objects.bulk_create(new, batch_size=BATCH)
    return {
        "added": len(new),
        "existing": len(keys) - len(new),
        "invalid_count": len(invalid),
        "invalid": invalid[:SHOWN_INVALID],
    }


@transaction.atomic
def remove_entry(*, entry, reason, by):
    entry = Suppression.objects.select_for_update().get(pk=entry.pk)
    if entry.removed_at:
        raise ValidationError({"reason": ["This entry is already removed."]})
    entry.removed_at, entry.removed_by = timezone.now(), by
    entry.removal_reason, entry.updated_by = reason, by
    entry.save(update_fields=[
        "removed_at", "removed_by", "removal_reason", "updated_by",
        "updated_at"])
    return entry
