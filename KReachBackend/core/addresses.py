"""
The one place phone numbers and email addresses are normalised, so contacts,
imports, the do-not-message list and sending always agree.
"""
import re

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

import phonenumbers

PHONE_CHARACTERS = re.compile(r"^\+?[0-9 ().\-]+$")
MAX_EMAIL = 254


def validate_region(value):
    if value not in phonenumbers.SUPPORTED_REGIONS:
        raise ValidationError("Enter a two letter country code, such as BD.")


def normalize_phone(raw, region, *, add_leading_zero=False):
    """
    Return (E.164 number, whether a leading zero was added), or raise
    ValueError. A local number that lost its leading zero, as spreadsheets do,
    is only repaired when asked: it cannot be told from a typing mistake.
    """
    text = str(raw).strip()
    if not PHONE_CHARACTERS.match(text):
        raise ValueError("Not a phone number.")
    digits = re.sub(r"\D", "", text)
    added = False
    prefix = phonenumbers.ndd_prefix_for_region(region, True)
    # Only a leading 0 is part of how a local number is written; the "1" of
    # North American numbers is optional.
    if not text.startswith("+") and prefix == "0" and digits[:1] != "0":
        code = str(phonenumbers.country_code_for_region(region))
        if digits.startswith(code) and _valid(f"+{digits}", region):
            text = f"+{digits}"
        elif add_leading_zero:
            text, added = prefix + digits, True
        else:
            raise ValueError("The number is missing its leading zero.")
    number = _valid(text, region)
    if not number:
        raise ValueError("Not a valid phone number.")
    return number, added


def _valid(text, region):
    try:
        parsed = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException:
        return None
    if parsed.extension or not phonenumbers.is_valid_number(parsed):
        return None
    return phonenumbers.format_number(
        parsed, phonenumbers.PhoneNumberFormat.E164)


def normalize_email(raw):
    value = str(raw).strip().lower()
    try:
        validate_email(value)
    except ValidationError:
        raise ValueError("Not a valid email address.")
    if len(value) > MAX_EMAIL:
        raise ValueError("Not a valid email address.")
    return value
