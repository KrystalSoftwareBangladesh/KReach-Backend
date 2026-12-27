from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.utils import timezone

from brand_api.models import SenderAccount
from campaign_api.models import Campaign
from campaign_api.services import lifecycle
from contact_api.models import ContactList, ContactListMember, Suppression
from message_api.models import Message
from message_api.services import sending
from message_api.tests.base import SendingTestCase
from template_api.models import Template

QUEUE = "message_api.tasks.send_message.apply_async"


class CampaignTestCase(SendingTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        queue = mock.patch(QUEUE)
        self.queue = queue.start()
        self.addCleanup(queue.stop)
        self.people = [
            self.contact(f"+880181234567{n}", name=f"P{n}") for n in range(3)]

    def post(self, path, data=None, who="sender", brand=None):
        self.act_as(who)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                self.url(path, brand), data or {}, format="json")

    def draft(self, **values):
        response = self.post("campaigns/", {
            "channel": "sms", "name": "Sale", "sender_id": self.sender.pk,
            "body": "Hi {{first_name}}", **values}, who="editor")
        self.assertEqual(response.status_code, 201, response.data)
        return Campaign.objects.get(pk=response.data["id"])

    def send(self, campaign, **data):
        return self.post(f"campaigns/{campaign.pk}/send/", data)

    def tick(self):
        with self.captureOnCommitCallbacks(execute=True):
            lifecycle.dispatch()

    def work(self):
        for pk in Message.objects.filter(
                status="queued").values_list("pk", flat=True):
            with self.captureOnCommitCallbacks(execute=True):
                sending.process(pk)

    def statuses(self):
        return sorted(Message.objects.values_list("status", flat=True))


class LifecycleTests(CampaignTestCase):
    def test_batches_until_completed(self):
        campaign = self.draft(batch_size=2)
        self.assertEqual(self.send(campaign).status_code, 200)
        self.tick()
        self.assertEqual(self.statuses(), ["queued", "queued", "waiting"])
        Campaign.objects.update(next_batch_at=timezone.now())
        self.tick()  # the first batch is still queued
        self.assertEqual(self.statuses(), ["queued", "queued", "waiting"])
        for _ in range(3):
            self.work()
            Campaign.objects.update(next_batch_at=timezone.now())
            self.tick()
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, "completed")
        self.assertEqual(self.statuses(), ["sent"] * 3)

    def test_completes_without_waiting_for_the_next_batch(self):
        campaign = self.draft()
        self.send(campaign)
        self.tick()
        self.work()
        self.tick()
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, "completed")

    def test_skips_are_recorded_with_a_reason(self):
        Suppression.objects.create(
            brand=self.brand, channel="sms", address=self.people[0].phone)
        self.people[1].consents.all().delete()
        self.contact(phone="", consent=False, email="a@example.test")
        campaign = self.draft()
        self.act_as("viewer")
        counts = self.client.get(
            self.url(f"campaigns/{campaign.pk}/audience/")).data
        self.assertEqual(counts, {
            "total": 4, "sendable": 1, "no_address": 1, "no_consent": 1,
            "suppressed": 1})
        self.send(campaign)
        self.tick()
        self.assertEqual(sorted(Message.objects.filter(
            status="skipped").values_list("skip_reason", flat=True)),
            ["no_address", "no_consent", "suppressed"])

    def test_a_list_audience_sends_once_per_contact(self):
        lists = [
            ContactList.objects.create(brand=self.brand, name=name)
            for name in ("A", "B")]
        for item in lists:
            ContactListMember.objects.create(
                contact_list=item, contact=self.people[0])
        campaign = self.draft(
            audience="lists", list_ids=[item.pk for item in lists])
        self.send(campaign)
        self.tick()
        self.assertEqual(Message.objects.count(), 1)

    def test_template_edits_do_not_reach_a_campaign(self):
        template = Template.objects.create(
            brand=self.brand, channel="sms", name="t", body="Old")
        campaign = self.draft(body=template.body)
        Template.objects.update(body="New")
        campaign.refresh_from_db()
        self.assertEqual(campaign.body, "Old")

    def test_cancel_stops_what_is_not_yet_sent(self):
        campaign = self.draft(batch_size=1)
        self.send(campaign)
        self.tick()
        queued = Message.objects.get(status="queued")
        response = self.post(f"campaigns/{campaign.pk}/cancel/")
        self.assertEqual(response.data["status"], "cancelled")
        sending.process(queued.pk)
        self.assertEqual(self.statuses(), ["cancelled"] * 3)

    def test_a_claim_after_cancel_does_not_send(self):
        campaign = self.draft(batch_size=1)
        self.send(campaign)
        self.tick()
        Campaign.objects.update(status="cancelled")
        self.work()
        self.assertNotIn("sent", self.statuses())

    def test_one_broken_campaign_does_not_block_another(self):
        broken, fine = self.draft(name="a"), self.draft(name="b")
        self.send(broken)
        self.send(fine)
        Campaign.objects.filter(pk=broken.pk).update(body="{{nope}}")
        with self.assertLogs("campaign_api", "ERROR"):
            self.tick()
        fine.refresh_from_db()
        self.assertEqual(fine.status, "sending")

    def test_scheduling_and_quiet_hours(self):
        campaign = self.draft()
        later = timezone.now() + timedelta(days=2)
        local = later.astimezone(self.brand.zone).replace(hour=23)
        response = self.send(
            campaign, scheduled_at=local.strftime("%Y-%m-%dT%H:%M"))
        self.assertIn("quiet hours", response.data["warning"])
        self.tick()
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(self.send(
            campaign, scheduled_at="2020-01-01T10:00").status_code, 400)

    def test_an_overdue_scheduler_is_stalled(self):
        campaign = self.draft()
        self.send(campaign)
        Campaign.objects.update(
            scheduled_at=timezone.now() - timedelta(minutes=6))
        campaign.refresh_from_db()
        self.assertTrue(lifecycle.is_stalled(campaign))


class CampaignRuleTests(CampaignTestCase):
    def test_roles_and_locked_states(self):
        campaign = self.draft()
        path = f"campaigns/{campaign.pk}/"
        self.assertEqual(
            self.post(path + "send/", who="editor").status_code, 403)
        self.send(campaign)
        self.act_as("editor")
        self.assertEqual(self.client.patch(
            self.url(path), {"name": "x"}).status_code, 403)
        self.tick()
        self.act_as("sender")
        self.assertEqual(self.client.patch(
            self.url(path), {"name": "x"}).status_code, 400)
        self.assertEqual(
            self.client.delete(self.url(path)).status_code, 400)

    def test_other_brands_are_unreachable(self):
        campaign = self.draft()
        for action in ("send/", "cancel/"):
            response = self.post(
                f"campaigns/{campaign.pk}/{action}", who="outsider",
                brand=self.other)
            self.assertEqual(response.status_code, 404)
        foreign = SenderAccount.objects.create(
            brand=self.other, name="x", channel="sms", provider="console")
        response = self.post("campaigns/", {
            "channel": "sms", "name": "n", "sender_id": foreign.pk,
            "body": "b"}, who="editor")
        self.assertIn("sender_id", response.data["errors"])

    def test_what_a_campaign_uses_cannot_be_deleted(self):
        item = ContactList.objects.create(brand=self.brand, name="A")
        self.draft(audience="lists", list_ids=[item.pk])
        self.act_as("admin")
        for path in (
                f"contact-lists/{item.pk}/",
                f"sender-accounts/{self.sender.pk}/"):
            self.assertEqual(
                self.client.delete(self.url(path)).status_code, 400, path)
