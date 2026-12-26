"""What exactly goes to one recipient."""
from message_api.providers import Outgoing
from template_api.services import content


def outgoing(message):
    source = message.campaign or message
    subject, body = content.render(
        message.channel, source.subject, source.body,
        name=message.name, brand=message.brand)
    return Outgoing(
        to=message.address, subject=subject, body=body, masked=message.masked)
