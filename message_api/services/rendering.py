"""What exactly goes to one recipient."""
from message_api.providers import Outgoing
from template_api.services import content


def outgoing(message):
    subject, body = content.render(
        message.channel, message.subject, message.body,
        name=message.name, brand=message.brand)
    return Outgoing(
        to=message.address, subject=subject, body=body, masked=message.masked)
