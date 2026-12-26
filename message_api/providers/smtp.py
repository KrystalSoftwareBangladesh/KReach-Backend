"""
SMTP with STARTTLS or SSL. The server is whatever a brand admin typed, so
private addresses are refused and the connection goes to the very address
that was checked, while TLS still verifies the host name.

Retried only when the message was certainly not accepted: no connection, or
a temporary (4xx) reply.
"""
import ipaddress
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from django.conf import settings

from message_api.providers.base import Provider, SendError
from template_api.services.content import html_to_text


def public_address(host, port):
    """The IP to connect to, or SendError."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise SendError(
            "The mail server name could not be found.", retry_safe=True)
    addresses = [item[4][0] for item in found]
    if not settings.ALLOW_PRIVATE_SMTP:
        for address in addresses:
            ip = ipaddress.ip_address(address.split("%")[0])
            if not ip.is_global or ip.is_multicast:
                raise SendError("The mail server address is not allowed.")
    return addresses[0]


class _Pinned:
    """Connect to the checked IP, but verify TLS against the host name."""

    def __init__(self, ip, host, **kwargs):
        self.ip = ip
        super().__init__(**kwargs)
        # smtplib sets this only when the host is given to the constructor,
        # which would connect before the address could be pinned.
        self._host = host

    def _get_socket(self, host, port, timeout):
        return super()._get_socket(self.ip, port, timeout)


class _Smtp(_Pinned, smtplib.SMTP):
    pass


class _SmtpSsl(_Pinned, smtplib.SMTP_SSL):
    def _get_socket(self, host, port, timeout):
        sock = socket.create_connection((self.ip, port), timeout)
        return self.context.wrap_socket(sock, server_hostname=self._host)


class SmtpProvider(Provider):
    def _connect(self):
        config = self.config
        host, port = config["host"], config["port"]
        ip = public_address(host, port)
        context = ssl.create_default_context()
        if config["security"] == "ssl":
            server = _SmtpSsl(
                ip, host, context=context, timeout=settings.SMTP_TIMEOUT)
        else:
            server = _Smtp(ip, host, timeout=settings.SMTP_TIMEOUT)
        code, _ = server.connect(host, port)
        if code != 220:
            raise smtplib.SMTPConnectError(code, "Refused")
        if config["security"] == "starttls":
            server.starttls(context=context)
        server.login(
            config["username"],
            self.account.get_credentials().get("password", ""))
        return server

    def _build(self, message):
        sender = self.config["from_email"]
        mail = EmailMessage()
        mail["From"] = formataddr((self.config.get("from_name", ""), sender))
        mail["To"] = message.to
        mail["Subject"] = message.subject
        mail["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
        if message.one_click_url:
            mail["List-Unsubscribe"] = f"<{message.one_click_url}>"
            mail["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        mail.set_content(html_to_text(message.body))
        mail.add_alternative(message.body, subtype="html")
        return mail

    def send(self, message):
        mail = self._build(message)
        try:
            server = self._connect()
        except smtplib.SMTPResponseException as error:
            raise SendError(
                f"The mail server refused the connection "
                f"({error.smtp_code}).",
                retry_safe=400 <= error.smtp_code < 500)
        except ssl.SSLError:
            raise SendError("The secure connection to the server failed.")
        except (OSError, smtplib.SMTPException):
            raise SendError(
                "Could not connect to the mail server.", retry_safe=True)

        try:
            server.send_message(mail)
        except smtplib.SMTPRecipientsRefused as error:
            code = next(iter(error.recipients.values()))[0]
            raise SendError(
                f"The mail server refused the address ({code}).",
                retry_safe=400 <= code < 500)
        except smtplib.SMTPResponseException as error:
            raise SendError(
                f"The mail server refused the message ({error.smtp_code}).",
                retry_safe=400 <= error.smtp_code < 500)
        except (OSError, smtplib.SMTPException):
            raise SendError(
                "The connection was lost. The message may have been sent.")
        finally:
            try:
                server.quit()
            except (OSError, smtplib.SMTPException):
                server.close()
        return mail["Message-ID"]
