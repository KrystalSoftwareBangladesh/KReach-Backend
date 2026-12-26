from rest_framework.test import APITestCase

from account_api.models import User
from brand_api.models import Brand, BrandMembership, Role

SMTP = {
    "name": "Mail", "channel": "email", "provider": "smtp",
    "config": {
        "host": "smtp.example.test", "port": 587, "security": "starttls",
        "username": "mailer", "from_email": "news@example.test",
    },
    "credentials": {"password": "smtp-secret-value"},
}


def make_user(name, **extra):
    return User.objects.create_user(f"{name}@example.test", "pass", **extra)


class BrandTestCase(APITestCase):
    """Two brands, one account per role in the first, one outsider."""

    def setUp(self):
        self.brand = Brand.objects.create(name="Acme")
        self.other = Brand.objects.create(name="Globex")
        self.root = make_user("root", is_superuser=True, is_staff=True)
        self.users = {}
        for role in Role:
            user = make_user(role.name.lower())
            BrandMembership.objects.create(
                brand=self.brand, user=user, role=role)
            self.users[role.name.lower()] = user
        self.outsider = make_user("outsider")
        BrandMembership.objects.create(
            brand=self.other, user=self.outsider, role=Role.ADMIN)

    def act_as(self, who):
        user = self.users.get(who) or getattr(self, who)
        self.client.force_authenticate(user)

    def url(self, path="", brand=None):
        return f"/api/v1/brands/{(brand or self.brand).pk}/{path}"
