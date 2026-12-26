from brand_api.models import Channel
from message_api.providers.base import Outgoing, Provider, SendError
from message_api.providers.console import ConsoleProvider
from message_api.providers.smtp import SmtpProvider
from message_api.providers.songbird import SongbirdProvider

PROVIDERS = {
    (Channel.SMS, "console"): ConsoleProvider,
    (Channel.SMS, "songbird"): SongbirdProvider,
    (Channel.EMAIL, "console"): ConsoleProvider,
    (Channel.EMAIL, "smtp"): SmtpProvider,
}


def sendable(account):
    return (account.channel, account.provider) in PROVIDERS


def get_provider(account):
    provider = PROVIDERS.get((account.channel, account.provider))
    if provider is None:
        raise SendError("This provider cannot send yet.")
    return provider(account)


__all__ = (
    "Outgoing",
    "PROVIDERS",
    "Provider",
    "SendError",
    "get_provider",
    "sendable",
)
