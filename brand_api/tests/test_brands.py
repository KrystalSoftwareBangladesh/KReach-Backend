from django.db import connection
from django.test.utils import CaptureQueriesContext

from brand_api.models import Brand, BrandMembership, Role
from brand_api.tests.base import BrandTestCase

LIST = "/api/v1/brands/"


class BrandApiTests(BrandTestCase):
    def test_sign_in_required(self):
        self.assertEqual(self.client.get(LIST).status_code, 401)
        self.assertEqual(self.client.get(self.url()).status_code, 401)

    def test_members_see_only_their_brands_with_their_role(self):
        self.act_as("editor")
        results = self.client.get(LIST).data["results"]
        self.assertEqual(
            [(b["name"], b["role"]) for b in results], [("Acme", "editor")])
        self.assertEqual(self.client.get(self.url()).data["role"], "editor")
        self.assertEqual(
            self.client.get(self.url(brand=self.other)).status_code, 404)

    def test_superuser_sees_all_as_admin(self):
        self.act_as("root")
        results = self.client.get(LIST).data["results"]
        self.assertEqual({b["role"] for b in results}, {"admin"})
        self.assertEqual(len(results), 2)

    def test_list_queries_do_not_grow_with_brands(self):
        self.act_as("viewer")
        with CaptureQueriesContext(connection) as one:
            self.client.get(LIST)
        BrandMembership.objects.create(
            brand=self.other, user=self.users["viewer"], role=Role.VIEWER)
        with CaptureQueriesContext(connection) as two:
            self.client.get(LIST)
        self.assertEqual(len(one), len(two))

    def test_only_superuser_creates_and_changes(self):
        for who in ("viewer", "admin"):
            self.act_as(who)
            self.assertEqual(
                self.client.post(LIST, {"name": "New"}).status_code, 403)
            self.assertEqual(self.client.patch(
                self.url(), {"name": "X"}).status_code, 403)
            self.assertEqual(
                self.client.post(self.url("deactivate/")).status_code, 403)
        self.act_as("outsider")
        self.assertEqual(self.client.patch(
            self.url(), {"name": "X"}).status_code, 404)

        self.act_as("root")
        response = self.client.post(
            LIST, {"name": "Acme", "country": "gb", "accent_color": "#0a0A0a"},
            format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["slug"], "acme-2")
        self.assertEqual(response.data["country"], "GB")
        self.assertEqual(
            Brand.objects.get(slug="acme-2").created_by, self.root)

    def test_invalid_values(self):
        self.act_as("root")
        response = self.client.post(LIST, {
            "name": "N", "timezone": "Moon/Base", "country": "B1",
            "accent_color": "red"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.data["errors"]),
            {"timezone", "country", "accent_color"})

    def test_brands_are_deactivated_not_deleted(self):
        self.act_as("root")
        self.assertEqual(self.client.delete(self.url()).status_code, 405)
        self.client.post(self.url("deactivate/"))
        self.act_as("admin")
        self.assertEqual(self.client.get(LIST).data["count"], 0)
        self.assertEqual(self.client.get(self.url()).status_code, 404)
        self.assertEqual(
            self.client.get(self.url("members/")).status_code, 404)
        self.act_as("root")
        self.client.post(self.url("restore/"))
        self.act_as("admin")
        self.assertEqual(self.client.get(self.url()).status_code, 200)
