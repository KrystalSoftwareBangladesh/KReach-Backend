"""
What each provider needs to be configured. Sending is added with the
channels (phases 5 and 7). The SMS gateway's address is a server setting,
never a brand's, so a saved key cannot be pointed elsewhere.
"""
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.validators import validate_email


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    type: str = "text"  # text, integer, email or choice
    required: bool = True
    choices: tuple = ()
    # Changing it sends saved secrets somewhere new, so they are asked again.
    binds_secrets: bool = False


@dataclass(frozen=True)
class Provider:
    key: str
    channel: str
    label: str
    config: tuple = ()
    secrets: tuple = ()
    at_least_one_of: tuple = ()


PROVIDERS = (
    Provider("console", "sms", "Console (sends nothing)"),
    Provider(
        "songbird", "sms", "Songbird",
        config=(
            Field("masked_sender_id", "Masked sender ID", required=False),
            Field("non_masked_sender_id", "Non-masked sender number",
                  required=False),
        ),
        secrets=(
            Field("api_key", "API key"),
            Field("secret_key", "Secret key"),
        ),
        at_least_one_of=("masked_sender_id", "non_masked_sender_id"),
    ),
    Provider("console", "email", "Console (sends nothing)"),
    Provider(
        "smtp", "email", "SMTP server",
        config=(
            Field("host", "Server", binds_secrets=True),
            Field("port", "Port", type="integer", binds_secrets=True),
            Field("security", "Security", type="choice",
                  choices=("starttls", "ssl", "none"), binds_secrets=True),
            Field("username", "Username", binds_secrets=True),
            Field("from_email", "From address", type="email"),
            Field("from_name", "From name", required=False),
        ),
        secrets=(Field("password", "Password"),),
    ),
)


def get_provider(channel, key):
    for provider in PROVIDERS:
        if (provider.channel, provider.key) == (channel, key):
            return provider
    return None


def _clean_value(field, value):
    """Return the value to store, or raise ValueError with a message."""
    if field.type == "integer":
        if isinstance(value, bool) or not str(value).isdigit() or not (
                0 < int(value) <= 65535):
            raise ValueError("Enter a number from 1 to 65535.")
        return int(value)
    if not isinstance(value, str) or len(value) > 255:
        raise ValueError("Enter text of at most 255 characters.")
    value = value.strip()
    if "\n" in value or "\r" in value:
        raise ValueError("Enter a single line.")
    if field.type == "choice" and value not in field.choices:
        raise ValueError(f"Choose one of: {', '.join(field.choices)}.")
    if field.type == "email":
        try:
            validate_email(value)
        except ValidationError:
            raise ValueError("Enter a valid email address.")
    return value


def clean_config(provider, config):
    """Return (values, errors); error keys look like `config.host`."""
    values, errors = {}, {}
    if not isinstance(config, dict):
        return values, {"config": ["Expected an object."]}
    known = {field.name for field in provider.config}
    for name in set(config) - known:
        errors[f"config.{name}"] = ["Unknown setting."]
    for field in provider.config:
        raw = config.get(field.name)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if field.required:
                errors[f"config.{field.name}"] = ["This field is required."]
            continue
        try:
            values[field.name] = _clean_value(field, raw)
        except ValueError as error:
            errors[f"config.{field.name}"] = [str(error)]
    if provider.at_least_one_of and not errors and not any(
            values.get(name) for name in provider.at_least_one_of):
        first = provider.at_least_one_of[0]
        errors[f"config.{first}"] = ["Enter at least one sender."]
    return values, errors
