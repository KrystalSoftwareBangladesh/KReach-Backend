from campaign_api.tests.test_campaigns import CampaignTestCase


class SummaryTests(CampaignTestCase):
    def get(self, who="viewer", brand=None, **params):
        self.act_as(who)
        return self.client.get(self.url("summary/", brand), params)

    def test_counts_match_the_lists(self):
        self.send(self.draft())
        self.tick()
        self.work()
        data = self.get().data
        self.assertEqual(data["contacts"], 3)
        self.assertEqual(data["sms"]["messages"]["sent"], 3)
        self.assertEqual(data["sms"]["failure_rate"], 0)
        self.assertEqual(data["sms"]["campaigns"]["sending"], 1)
        self.assertIsNone(data["email"]["failure_rate"])
        listed = self.client.get(
            self.url("messages/"), {"status": "sent", "period": "7d"})
        self.assertEqual(listed.data["count"], 3)

    def test_access_and_period(self):
        self.assertEqual(self.get("outsider").status_code, 404)
        self.assertEqual(self.get(period="year").status_code, 400)
