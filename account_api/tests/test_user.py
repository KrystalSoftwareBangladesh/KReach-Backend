import os
from unittest import mock

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from account_api.models import User

PASSWORD = "a-long-test-passphrase"


class UserModelTests(TestCase):
    def test_email_is_stored_lowercase_and_unique(self):
        user = User.objects.create_user(" Person@Example.TEST ", PASSWORD)
        self.assertEqual(user.email, "person@example.test")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("PERSON@example.test", PASSWORD)

    def test_createsuperuser_command(self):
        with mock.patch.dict(
                os.environ, {"DJANGO_SUPERUSER_PASSWORD": PASSWORD}):
            call_command(
                "createsuperuser", email="boss@example.test",
                interactive=False, verbosity=0)
        user = User.objects.get(email="boss@example.test")
        self.assertTrue(user.is_superuser and user.is_staff)

    def test_admin_add_and_change_pages(self):
        boss = User.objects.create_superuser("boss@example.test", PASSWORD)
        self.client.force_login(boss)
        for url in ("/admin/account_api/user/",
                    "/admin/account_api/user/add/",
                    f"/admin/account_api/user/{boss.pk}/change/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
