import logging
import uuid

from message_api.providers.base import Provider

logger = logging.getLogger(__name__)


class ConsoleProvider(Provider):
    """Sends nothing. The default for development and trying things out."""

    def send(self, message):
        logger.info("Console provider: message of %s characters",
                    len(message.body))
        return f"console-{uuid.uuid4().hex}"
