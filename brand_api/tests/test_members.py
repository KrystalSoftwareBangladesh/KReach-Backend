import threading

from django.db import connection
from django.test import TransactionTestCase

from rest_framework.exceptions import ValidationError

from brand_api.models import Brand, BrandMembership, Role
from brand_api.services import membership as service
from brand_api.tests.base import BrandTestCase, make_user


class MemberApiTests(BrandTestCase):
    def member(self, who, brand=None):
        return BrandMembership.objects.get(
            brand=brand or self.brand, user=self.users[who])

    def test_only_admins(self):
        target = f"members/{self.member('viewer').pk}/"
        for who, expected in (
                ("viewer", 403), ("editor", 403), ("sender", 403),
                ("outsider", 404)):
            self.act_as(who)
            calls = (
                self.client.get(self.url("members/")),
                self.client.get(self.url(target)),
                self.client.post(self.url("members/"), {}),
                self.client.patch(self.url(target), {"role": "admin"}),
                self.client.delete(self.url(target)),
            )
            self.assertEqual(
                [r.status_code for r in calls], [expected] * 5, who)

    def test_another_brands_member_is_not_found(self):
        foreign = BrandMembership.objects.get(user=self.outsider)
        self.act_as("admin")
        target = self.url(f"members/{foreign.pk}/")
        self.assertEqual(self.client.get(target).status_code, 404)
        self.assertEqual(self.client.delete(target).status_code, 404)
        self.assertEqual(
            self.client.get(self.url("members/")).data["count"], 4)

    def test_add_change_and_remove(self):
        make_user("new")
        self.act_as("admin")
        data = {"email": " NEW@example.test", "role": "sender"}
        response = self.client.post(self.url("members/"), data)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["role"], "sender")
        self.assertEqual(
            self.client.post(self.url("members/"), data).status_code, 400)
        target = self.url(f"members/{response.data['id']}/")
        self.assertEqual(self.client.patch(
            target, {"role": "viewer"}).data["role"], "viewer")
        self.assertEqual(self.client.delete(target).status_code, 204)

    def test_admins_cannot_create_accounts(self):
        self.act_as("admin")
        response = self.client.post(
            self.url("members/"),
            {"email": "nobody@example.test", "role": "viewer"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data["errors"])

    def test_last_admin_stays(self):
        self.act_as("admin")
        target = self.url(f"members/{self.member('admin').pk}/")
        self.assertEqual(self.client.delete(target).status_code, 400)
        self.assertEqual(
            self.client.patch(target, {"role": "viewer"}).status_code, 400)
        self.assertEqual(self.member("admin").role, Role.ADMIN)


class ConcurrentAdminRemovalTests(TransactionTestCase):
    def test_two_admins_cannot_remove_each_other(self):
        brand = Brand.objects.create(name="Acme")
        admins = [
            BrandMembership.objects.create(
                brand=brand, user=make_user(name), role=Role.ADMIN)
            for name in ("one", "two")]
        start, refused = threading.Barrier(2), []

        def remove(membership):
            try:
                start.wait(timeout=10)
                service.remove_member(membership=membership)
            except ValidationError:
                refused.append(membership)
            finally:
                connection.close()

        threads = [
            threading.Thread(target=remove, args=(m,)) for m in admins]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(len(refused), 1)
        self.assertEqual(BrandMembership.objects.count(), 1)
