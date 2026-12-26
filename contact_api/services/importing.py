"""
Contact import. Preview and import use the same plan, so what is shown is
what happens. An existing contact only gets blank fields filled in.
"""
import re
from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from contact_api.models import (
    Consent,
    Contact,
    ContactListMember,
    Suppression,
)
from contact_api.services.contacts import lock_brand
from contact_api.services.status import ADDRESS_FIELDS
from KReachBackend.core.addresses import normalize_email, normalize_phone

HEADERS = {
    "name": {"name", "full name", "customer name"},
    "phone": {"phone", "mobile", "phone number", "mobile number", "number"},
    "email": {"email", "e-mail", "email address"},
}
LOOKS_LIKE_PHONE = re.compile(r"^\+?[0-9 ().\-]{6,}$")
SHOWN_ERRORS = 100
BATCH = 1000


@dataclass
class Person:
    line: int
    name: str = ""
    phone: str = ""
    email: str = ""
    zero_added: bool = False
    contact: Contact | None = None
    changed: bool = False
    consents: list = field(default_factory=list)


def find_columns(rows):
    """Column numbers from the header row, or None when there is none."""
    cells = [cell.lower() for cell in rows[0][1]]
    columns = {
        key: cells.index(alias)
        for key, aliases in HEADERS.items()
        for alias in aliases if alias in cells}
    if not columns:
        return None
    if "phone" not in columns and "email" not in columns:
        raise ValidationError(
            {"file": ["Add a column named phone or email."]})
    return columns


def _values(cells, columns):
    if columns:
        return {
            key: cells[index] if index < len(cells) else ""
            for key, index in columns.items()}
    values = {}
    for cell in filter(None, cells):
        if "@" in cell:
            key = "email"
        elif LOOKS_LIKE_PHONE.match(cell):
            key = "phone"
        else:
            key = "name"
        values.setdefault(key, cell)
    return values


def _parse(rows, region, add_leading_zero):
    columns = find_columns(rows)
    people, errors, seen = [], [], set()
    for line, cells in rows[1 if columns else 0:]:
        values = _values(cells, columns)
        person = Person(line, name=values.get("name", "")[:200])
        try:
            if values.get("phone"):
                person.phone, person.zero_added = normalize_phone(
                    values["phone"], region,
                    add_leading_zero=add_leading_zero)
            if values.get("email"):
                person.email = normalize_email(values["email"])
        except ValueError as error:
            errors.append((line, str(error)))
            continue
        addresses = {("phone", person.phone), ("email", person.email)}
        addresses = {pair for pair in addresses if pair[1]}
        if not addresses:
            errors.append((line, "No phone number or email address."))
        elif addresses & seen:
            errors.append((line, "Repeats an earlier row."))
        else:
            seen |= addresses
            people.append(person)
    return people, errors


def _chunks(items):
    for start in range(0, len(items), BATCH):
        yield items[start:start + BATCH]


def _existing(brand, key, values):
    found = {}
    for chunk in _chunks(values):
        for contact in Contact.objects.filter(
                brand=brand, deleted_at__isnull=True, **{f"{key}__in": chunk}):
            found[getattr(contact, key)] = contact
    return found


def _match(brand, people, errors):
    """Attaches existing contacts and works out what would change."""
    by = {
        key: _existing(
            brand, key, [getattr(p, key) for p in people if getattr(p, key)])
        for key in ("phone", "email")}
    matched, claimed = [], set()
    for person in people:
        phone = by["phone"].get(person.phone)
        email = by["email"].get(person.email)
        if phone and email and phone.pk != email.pk:
            errors.append((
                person.line,
                "The number and the email belong to different contacts."))
            continue
        contact = phone or email
        if contact:
            if contact.pk in claimed:
                errors.append((person.line, "Repeats an earlier row."))
                continue
            claimed.add(contact.pk)
            person.contact = contact
        matched.append(person)
    return matched, claimed


def _apply(brand, people, channels, contact_ids, by):
    """Sets the new values on contacts in memory and collects consents."""
    known = set()
    for chunk in _chunks(list(contact_ids)):
        known.update(Consent.objects.filter(contact__in=chunk).values_list(
            "contact_id", "channel", "address"))
    for person in people:
        if person.contact is None:
            person.contact = Contact(
                brand=brand, name=person.name, phone=person.phone,
                email=person.email, created_by=by, updated_by=by)
        else:
            for key in ("name", "phone", "email"):
                if getattr(person, key) and not getattr(person.contact, key):
                    setattr(person.contact, key, getattr(person, key))
                    person.changed = True
        for channel in channels:
            row_address = getattr(person, ADDRESS_FIELDS[channel])
            # The permission is for the address in the file, so it counts
            # only if that is the address the contact has.
            if row_address and row_address == getattr(
                    person.contact, ADDRESS_FIELDS[channel]):
                key = (person.contact.pk, channel, row_address)
                if key not in known:
                    person.consents.append((channel, row_address))


def _suppressed(brand, people, channels):
    """How many rows are on the do-not-message list for a chosen channel."""
    listed = set()
    for channel in channels:
        addresses = [getattr(p, ADDRESS_FIELDS[channel]) for p in people]
        for chunk in _chunks([a for a in addresses if a]):
            listed.update(
                (channel, address) for address in Suppression.objects.filter(
                    brand=brand, channel=channel, address__in=chunk,
                    removed_at__isnull=True,
                ).values_list("address", flat=True))
    return sum(
        any((c, getattr(p, ADDRESS_FIELDS[c])) in listed for c in channels)
        for p in people)


def _write(people, consent, contact_list, by):
    new = [p.contact for p in people if p.contact.pk is None]
    changed = [p.contact for p in people if p.changed]
    Contact.objects.bulk_create(new, batch_size=BATCH)
    now = timezone.now()
    for contact in changed:
        contact.updated_by, contact.updated_at = by, now
    Contact.objects.bulk_update(
        changed, ["name", "phone", "email", "updated_by", "updated_at"],
        batch_size=BATCH)
    Consent.objects.bulk_create([
        Consent(
            contact=person.contact, channel=channel, address=address,
            source=consent["source"], confirmed_by=by, confirmed_at=now)
        for person in people for channel, address in person.consents
    ], batch_size=BATCH, ignore_conflicts=True)
    if contact_list:
        ContactListMember.objects.bulk_create([
            ContactListMember(contact_list=contact_list, contact=p.contact)
            for p in people
        ], batch_size=BATCH, ignore_conflicts=True)


@transaction.atomic
def import_contacts(*, brand, rows, consent, by, contact_list=None,
                    add_leading_zero=False, commit=False):
    if commit:
        lock_brand(brand)
    if not rows:
        raise ValidationError({"file": ["There is nothing to import."]})
    people, errors = _parse(rows, brand.country, add_leading_zero)
    people, contact_ids = _match(brand, people, errors)
    is_new = {p.line for p in people if p.contact is None}
    _apply(brand, people, consent["channels"], contact_ids, by)
    updated = sum(
        p.line not in is_new and (p.changed or bool(p.consents))
        for p in people)
    result = {
        "committed": commit,
        "created": len(is_new),
        "updated": updated,
        "unchanged": len(people) - len(is_new) - updated,
        "suppressed": _suppressed(brand, people, consent["channels"]),
        "leading_zero_added": sum(p.zero_added for p in people),
        "error_count": len(errors),
        "errors": [
            {"line": line, "message": message}
            for line, message in sorted(errors)[:SHOWN_ERRORS]],
    }
    if commit:
        _write(people, consent, contact_list, by)
    return result
