from brand_api.models import SenderAccount
from brand_api.tests.base import BrandTestCase
from contact_api.models import Consent, Contact

# Example numbers only: the repository is public.
PHONE = "+8801812345678"


class SendingTestCase(BrandTestCase):
    def setUp(self):
        super().setUp()
        self.sender = SenderAccount.objects.create(
            brand=self.brand, name="SMS", channel="sms", provider="console")

    def contact(self, phone=PHONE, consent=True, brand=None, **extra):
        contact = Contact.objects.create(
            brand=brand or self.brand, phone=phone, **extra)
        if consent:
            Consent.objects.create(
                contact=contact, channel="sms", address=phone, source="x",
                confirmed_at=contact.created_at)
        return contact
