from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

import requests

from brand_api.models import SenderAccount
from contact_api.models import Suppression
from message_api.models import Message
from message_api.providers import SendError
from message_api.providers.songbird import SongbirdProvider
from message_api.services import sending
from message_api.tests.base import PHONE, SendingTestCase

SEND = "message_api.providers.console.ConsoleProvider.send"
QUEUE = "message_api.tasks.send_message.apply_async"


class PipelineTests(SendingTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        queue = mock.patch(QUEUE)
        self.queue = queue.start()
        self.addCleanup(queue.stop)

    def message(self, **values):
        if "contact" not in values:
            values["contact"] = self.contact()
        return Message.objects.create(
            brand=self.brand, sender=self.sender, channel="sms",
            address=PHONE, body="Hi {{first_name}}",
            queued_at=timezone.now(), **values)

    def process(self, message):
        sending.process(message.pk)
        message.refresh_from_db()
        return message

    def test_a_duplicate_task_does_not_send_again(self):
        message = self.message(name="Rina Akter")
        with mock.patch(SEND, return_value="id-1") as send:
            self.process(message)
            self.process(message)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0].body, "Hi Rina")
        self.assertEqual(message.status, "sent")

    def test_crash_while_sending_is_never_resent(self):
        message = self.message()
        with mock.patch(SEND, side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                sending.process(message.pk)
        Message.objects.update(
            claimed_at=timezone.now() - timedelta(minutes=11))
        sending.recover()
        with mock.patch(SEND) as send:
            self.process(message)
        send.assert_not_called()
        self.assertEqual(message.status, "failed")
        self.assertIn("may have been sent", message.error)

    def test_only_a_safe_failure_is_retried_and_not_forever(self):
        message = self.message()
        error = SendError("busy", retry_safe=True)
        with mock.patch(SEND, side_effect=error):
            for expected in ("queued", "queued", "failed"):
                Message.objects.update(next_attempt_at=None)
                self.assertEqual(self.process(message).status, expected)
        other = self.message(contact=message.contact)
        with mock.patch(SEND, side_effect=SendError("timeout")):
            self.assertEqual(self.process(other).status, "failed")

    def test_broker_outage_then_recovery(self):
        self.queue.side_effect = OSError("no broker")
        message = self.message()
        with self.assertLogs("message_api", "WARNING"):
            sending.enqueue([message.pk])  # must not raise
        Message.objects.update(
            queued_at=timezone.now() - timedelta(minutes=6))
        self.queue.side_effect = None
        self.assertEqual(sending.recover(), 1)
        self.assertEqual(self.process(message).status, "sent")

    def test_rechecked_just_before_sending(self):
        contact = self.contact()
        suppressed = self.message(contact=contact)
        Suppression.objects.create(
            brand=self.brand, channel="sms", address=PHONE)
        self.assertEqual(
            self.process(suppressed).skip_reason, "suppressed")
        Suppression.objects.all().delete()
        contact.consents.all().delete()
        self.assertEqual(
            self.process(self.message(contact=contact)).skip_reason,
            "no_consent")

    def test_rate_limit_waits_without_using_a_retry(self):
        SenderAccount.objects.update(rate_limit_per_minute=1)
        contact = self.contact()
        first, second = (
            self.message(contact=contact), self.message(contact=contact))
        self.process(first)
        self.process(second)
        self.assertEqual(
            (second.status, second.attempts), ("queued", 0))
        self.assertIsNotNone(second.next_attempt_at)


class TestSendApiTests(SendingTestCase):
    def send(self, who="sender", brand=None, **values):
        self.act_as(who)
        data = {
            "sender_id": self.sender.pk, "to": "01812345678",
            "body": "Hello", **values}
        with mock.patch(QUEUE) as queue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    self.url("messages/test/", brand), data, format="json")
        return response, queue

    def test_send_queues_one_message(self):
        response, queue = self.send()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["address"], PHONE)
        queue.assert_called_once()

    def test_roles_isolation_and_suppression(self):
        self.assertEqual(self.send("editor")[0].status_code, 403)
        self.assertEqual(
            self.send("outsider", self.other)[0].status_code, 400)
        Suppression.objects.create(
            brand=self.brand, channel="sms", address=PHONE)
        self.assertIn("to", self.send()[0].data["errors"])

    def test_log_filters(self):
        self.send()
        self.act_as("viewer")
        url = self.url("messages/")
        params = {"status": "queued,sent", "period": "today"}
        self.assertEqual(self.client.get(url, params).data["count"], 1)
        self.assertEqual(
            self.client.get(url, {"status": "sent"}).data["count"], 0)
        self.assertEqual(
            self.client.get(url, {"status": "x"}).status_code, 400)


@override_settings(SONGBIRD_SMS_BASE_URL="http://gateway.invalid/api")
class SongbirdTests(SendingTestCase):
    def provider(self):
        self.sender.provider = "songbird"
        self.sender.config = {"masked_sender_id": "ACME"}
        self.sender.set_credentials({"api_key": "k", "secret_key": "s"})
        return SongbirdProvider(self.sender)

    def send(self, **post):
        from message_api.providers import Outgoing
        with mock.patch.object(requests, "post", **post) as call:
            result = self.provider().send(Outgoing(to=PHONE, body="x"))
        return result, call

    def answer(self, data, status=200):
        return mock.Mock(status_code=status, json=lambda: data)

    def test_accepted(self):
        result, call = self.send(
            return_value=self.answer({"Status": "0", "Message_ID": "9"}))
        self.assertEqual(result, "9")
        self.assertEqual(
            call.call_args.kwargs["json"]["toUser"], "8801812345678")

    def test_what_may_be_retried(self):
        cases = (
            ({"return_value": self.answer({"Status": "137"})}, True),
            ({"return_value": self.answer({"Status": "-61"})}, False),
            ({"return_value": self.answer({}, 502)}, True),
            ({"side_effect": requests.ConnectTimeout()}, True),
            ({"side_effect": requests.ReadTimeout()}, False),
        )
        for post, retry_safe in cases:
            with self.assertRaises(SendError) as caught:
                self.send(**post)
            self.assertEqual(caught.exception.retry_safe, retry_safe, post)
