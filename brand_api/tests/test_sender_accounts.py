import copy

from django.conf import settings
from django.test import override_settings

from cryptography.fernet import Fernet

from brand_api.models import SenderAccount
from brand_api.tests.base import SMTP, BrandTestCase

SECRET = SMTP["credentials"]["password"]


class SenderAccountApiTests(BrandTestCase):
    def create(self, data=SMTP, brand=None):
        return self.client.post(
            self.url("sender-accounts/", brand), data, format="json")

    def make(self):
        self.act_as("admin")
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        self.path = self.url(f"sender-accounts/{response.data['id']}/")
        return SenderAccount.objects.get(pk=response.data["id"])

    def patch(self, data):
        return self.client.patch(self.path, data, format="json")

    def test_secrets_are_encrypted_and_never_returned(self):
        account = self.make()
        self.assertNotIn(SECRET, account.credentials_encrypted)
        self.assertEqual(account.get_credentials(), {"password": SECRET})
        for who in ("admin", "root", "viewer"):
            self.act_as(who)
            for path in (self.path, self.url("sender-accounts/")):
                body = self.client.get(path).content.decode()
                self.assertNotIn(SECRET, body)
                self.assertNotIn(account.credentials_encrypted, body)

    def test_members_see_names_only_admins_see_settings(self):
        self.make()
        self.act_as("viewer")
        self.assertEqual(
            set(self.client.get(self.path).data),
            {"id", "name", "channel", "provider"})
        self.act_as("admin")
        self.assertEqual(
            self.client.get(self.path).data["saved_credentials"], ["password"])

    def test_only_admins_write(self):
        self.make()
        for who in ("viewer", "editor", "sender"):
            self.act_as(who)
            self.assertEqual(self.create().status_code, 403)
            self.assertEqual(self.patch({"name": "X"}).status_code, 403)
            self.assertEqual(
                self.client.delete(self.path).status_code, 403)

    def test_brands_are_isolated(self):
        account = self.make()
        self.act_as("outsider")
        self.assertEqual(self.client.get(self.path).status_code, 404)
        self.assertEqual(self.create().status_code, 404)
        under_own = self.url(f"sender-accounts/{account.pk}/", self.other)
        for response in (
                self.client.get(under_own),
                self.client.patch(under_own, {"name": "X"}, format="json"),
                self.client.delete(under_own)):
            self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(
            self.url("sender-accounts/", self.other)).data["count"], 0)

    def test_blank_password_keeps_the_saved_one(self):
        account = self.make()
        response = self.patch(
            {"name": "Renamed", "credentials": {"password": ""}})
        self.assertEqual(response.status_code, 200, response.data)
        config = {**SMTP["config"], "from_name": "Acme"}
        self.assertEqual(self.patch({"config": config}).status_code, 200)
        account.refresh_from_db()
        self.assertEqual(account.get_credentials(), {"password": SECRET})

    def test_changing_where_the_password_goes_asks_for_it_again(self):
        account = self.make()
        for name, value in (
                ("host", "other.example.test"), ("port", 25),
                ("security", "none"), ("username", "someone")):
            config = {**SMTP["config"], name: value}
            response = self.patch({"config": config})
            self.assertEqual(response.status_code, 400, name)
            self.assertIn("credentials.password", response.data["errors"])
        account.refresh_from_db()
        self.assertEqual(account.config["host"], "smtp.example.test")
        response = self.patch({
            "config": {**SMTP["config"], "host": "other.example.test"},
            "credentials": {"password": "new-secret"}})
        self.assertEqual(response.status_code, 200, response.data)

    def test_validation(self):
        self.act_as("admin")
        data = copy.deepcopy(SMTP)
        data["config"].update(port=70000, security="maybe", extra="x")
        data.pop("credentials")
        errors = self.create(data).data["errors"]
        self.assertEqual(set(errors), {
            "config.port", "config.security", "config.extra",
            "credentials.password"})
        response = self.create({**SMTP, "provider": "songbird"})
        self.assertIn("provider", response.data["errors"])

    def test_songbird_needs_a_sender(self):
        self.act_as("admin")
        data = {
            "name": "SMS", "channel": "sms", "provider": "songbird",
            "credentials": {"api_key": "a", "secret_key": "b"}}
        self.assertIn(
            "config.masked_sender_id", self.create(data).data["errors"])
        data["config"] = {"masked_sender_id": "ACME"}
        self.assertEqual(self.create(data).status_code, 201)

    def test_names_are_unique_until_deleted(self):
        self.make()
        response = self.create({**SMTP, "name": "MAIL"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.delete(self.path).status_code, 204)
        self.assertEqual(self.client.get(self.path).status_code, 404)
        self.assertEqual(self.create().status_code, 201)

    def test_replaced_key_still_reads_old_secrets(self):
        account = self.make()
        with override_settings(FIELD_ENCRYPTION_KEYS=[
                Fernet.generate_key().decode(),
                *settings.FIELD_ENCRYPTION_KEYS]):
            self.assertEqual(account.get_credentials(), {"password": SECRET})

    def test_provider_list(self):
        url = "/api/v1/sender-providers/"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.act_as("viewer")
        keys = {(p["channel"], p["key"]) for p in self.client.get(url).data}
        self.assertEqual(keys, {
            ("sms", "console"), ("sms", "songbird"),
            ("email", "console"), ("email", "smtp")})
