import smtplib
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from brand_api.models import SenderAccount
from contact_api.models import Consent, Contact, Suppression
from message_api.models import Message
from message_api.providers import Outgoing, SendError
from message_api.providers.smtp import public_address, SmtpProvider
from message_api.services import sending
from message_api.tests.base import SendingTestCase

SEND = "message_api.providers.console.ConsoleProvider.send"
QUEUE = "message_api.tasks.send_message.apply_async"
ADDRESS = "rina@example.test"
URLS = {
    "PUBLIC_WEB_URL": "https://web.example.test",
    "PUBLIC_API_URL": "https://api.example.test",
}


@override_settings(**URLS)
class UnsubscribeTests(SendingTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.email = SenderAccount.objects.create(
            brand=self.brand, name="Mail", channel="email",
            provider="console")
        self.person = Contact.objects.create(brand=self.brand, email=ADDRESS)
        Consent.objects.create(
            contact=self.person, channel="email", address=ADDRESS,
            source="x", confirmed_at=timezone.now())

    def message(self):
        return Message.objects.create(
            brand=self.brand, sender=self.email, channel="email",
            contact=self.person, address=ADDRESS, subject="Hi",
            body="<p>News</p>", queued_at=timezone.now())

    def send(self, message):
        with mock.patch(SEND, return_value="id") as send:
            sending.process(message.pk)
        message.refresh_from_db()
        return send

    def path(self, message):
        return f"/api/v1/public/unsubscribe/{message.token}/"

    def test_link_is_added_and_stops_queued_messages(self):
        first, queued = self.message(), self.message()
        content = self.send(first).call_args.args[0]
        self.assertIn(
            f"https://web.example.test/unsubscribe/{first.token}",
            content.body)
        self.assertIn(self.path(first), content.one_click_url)

        self.client.logout()
        page = self.client.get(self.path(first))
        self.assertEqual(page.data["address"], "r***@example.test")
        self.assertFalse(page.data["unsubscribed"])
        self.assertFalse(Suppression.objects.exists())

        one_click = self.client.post(
            self.path(first), "List-Unsubscribe=One-Click",
            content_type="application/x-www-form-urlencoded")
        self.assertEqual(one_click.status_code, 200)
        self.client.post(self.path(first))  # repeating is harmless
        self.assertEqual(Suppression.objects.get().brand, self.brand)
        self.send(queued).assert_not_called()
        self.assertEqual(queued.skip_reason, "suppressed")

    def test_works_for_a_deactivated_brand_and_a_new_secret_key(self):
        message = self.message()
        self.send(message)
        self.brand.is_active = False
        self.brand.save()
        with override_settings(SECRET_KEY="a-different-key" * 4):
            self.assertEqual(
                self.client.post(self.path(message)).status_code, 200)
        self.assertEqual(self.client.get(
            "/api/v1/public/unsubscribe/nope/").status_code, 404)

    @override_settings(PUBLIC_API_URL="")
    def test_nothing_is_sent_without_public_addresses(self):
        self.act_as("sender")
        response = self.client.post(self.url("messages/test/"), {
            "sender_id": self.email.pk, "to": ADDRESS, "subject": "s",
            "body": "<p>b</p>"}, format="json")
        self.assertIn("sender_id", response.data["errors"])


class SmtpTests(SendingTestCase):
    def provider(self):
        sender = SenderAccount(
            brand=self.brand, channel="email", provider="smtp", config={
                "host": "mail.example.test", "port": 587,
                "security": "starttls", "username": "u",
                "from_email": "shop@example.test", "from_name": "Acme"})
        sender.set_credentials({"password": "p"})
        return SmtpProvider(sender)

    def send(self, server=None, connect=None):
        content = Outgoing(
            to=ADDRESS, subject="s", body="<p>b</p>",
            one_click_url="https://api.example.test/u/")
        with mock.patch.object(
                SmtpProvider, "_connect", return_value=server,
                side_effect=connect):
            return self.provider().send(content)

    def test_parts_and_headers(self):
        server = mock.Mock()
        self.assertIn("@example.test", self.send(server))
        mail = server.send_message.call_args.args[0]
        self.assertEqual(
            mail["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        types = [part.get_content_type() for part in mail.iter_parts()]
        self.assertEqual(types, ["text/plain", "text/html"])

    def test_what_may_be_retried(self):
        during = (
            (smtplib.SMTPDataError(451, "later"), True),
            (smtplib.SMTPDataError(554, "no"), False),
            (smtplib.SMTPRecipientsRefused({ADDRESS: (550, b"")}), False),
            (TimeoutError(), False),
            (smtplib.SMTPServerDisconnected(), False),
        )
        for error, retry_safe in during:
            server = mock.Mock(**{"send_message.side_effect": error})
            with self.assertRaises(SendError) as caught:
                self.send(server)
            self.assertEqual(caught.exception.retry_safe, retry_safe, error)
        for error, retry_safe in (
                (TimeoutError(), True),
                (smtplib.SMTPAuthenticationError(535, "bad"), False)):
            with self.assertRaises(SendError) as caught:
                self.send(connect=error)
            self.assertEqual(caught.exception.retry_safe, retry_safe, error)

    @override_settings(ALLOW_PRIVATE_SMTP=False)
    def test_private_servers_are_refused(self):
        for host in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
            with self.assertRaises(SendError, msg=host):
                public_address(host, 25)
