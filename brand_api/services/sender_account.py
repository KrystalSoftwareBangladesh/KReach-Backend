from django.db import IntegrityError, transaction

from rest_framework.exceptions import ValidationError

from brand_api.models import SenderAccount
from brand_api.providers import clean_config, get_provider

NAME_TAKEN = {"name": ["This brand already has a sender with this name."]}


def _check_name(brand, name, exclude_pk=None):
    taken = SenderAccount.objects.filter(
        brand=brand, name__iexact=name, deleted_at__isnull=True)
    if taken.exclude(pk=exclude_pk).exists():
        raise ValidationError(NAME_TAKEN)


def _clean_secrets(provider, secrets):
    """Blank values are dropped, so an untouched form keeps what is saved."""
    known = {field.name for field in provider.secrets}
    errors = {
        f"credentials.{name}": ["Unknown setting."]
        for name in set(secrets) - known}
    values = {}
    for name, value in secrets.items():
        if value in (None, ""):
            continue
        if not isinstance(value, str) or len(value) > 500:
            errors[f"credentials.{name}"] = [
                "Enter text of at most 500 characters."]
        else:
            values[name] = value
    return values, errors


def _require_secrets(provider, stored, errors, message):
    for field in provider.secrets:
        if not stored.get(field.name):
            errors.setdefault(f"credentials.{field.name}", [message])


def _save(account):
    try:
        with transaction.atomic():
            account.save()
    except IntegrityError:
        raise ValidationError(NAME_TAKEN)
    return account


@transaction.atomic
def create_account(*, brand, data, by):
    provider = get_provider(data["channel"], data["provider"])
    if provider is None:
        raise ValidationError(
            {"provider": ["Not a provider for this channel."]})
    config, errors = clean_config(provider, data.get("config", {}))
    secrets, secret_errors = _clean_secrets(
        provider, data.get("credentials", {}))
    errors.update(secret_errors)
    _require_secrets(provider, secrets, errors, "This field is required.")
    if errors:
        raise ValidationError(errors)

    _check_name(brand, data["name"])
    account = SenderAccount(
        brand=brand, name=data["name"], channel=provider.channel,
        provider=provider.key, config=config, created_by=by, updated_by=by,
        rate_limit_per_minute=data.get("rate_limit_per_minute", 60))
    account.set_credentials(secrets)
    return _save(account)


@transaction.atomic
def update_account(*, account, data, by):
    account = SenderAccount.objects.select_for_update().get(pk=account.pk)
    provider = get_provider(account.channel, account.provider)
    errors, rebound = {}, False

    if "config" in data:
        config, errors = clean_config(provider, data["config"])
        rebound = any(
            config.get(field.name) != account.config.get(field.name)
            for field in provider.config if field.binds_secrets)
        account.config = config

    secrets, secret_errors = _clean_secrets(
        provider, data.get("credentials", {}))
    errors.update(secret_errors)
    if rebound:
        _require_secrets(
            provider, secrets, errors,
            "Enter it again, because the server or username changed.")
    if errors:
        raise ValidationError(errors)
    if secrets:
        account.set_credentials({**account.get_credentials(), **secrets})

    if "name" in data:
        _check_name(account.brand, data["name"], exclude_pk=account.pk)
        account.name = data["name"]
    account.rate_limit_per_minute = data.get(
        "rate_limit_per_minute", account.rate_limit_per_minute)
    account.updated_by = by
    return _save(account)
