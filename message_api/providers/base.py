from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Outgoing:
    to: str
    body: str
    subject: str = ""
    masked: bool = True
    unsubscribe_url: str = ""
    one_click_url: str = ""


class SendError(Exception):
    """`retry_safe` is True only if the message was certainly not taken."""

    def __init__(self, detail, *, retry_safe=False):
        super().__init__(detail)
        self.retry_safe = retry_safe


class Provider(ABC):
    can_check_delivery = False

    def __init__(self, account):
        self.account = account
        self.config = account.config

    @abstractmethod
    def send(self, message):
        """Send `Outgoing`; return the provider's message id."""

    def delivery_status(self, message_id):
        raise SendError("This provider cannot report delivery.")
