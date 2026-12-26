import io
import threading

from django.db import connection
from django.test import SimpleTestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext

from openpyxl import Workbook

from brand_api.models import Brand
from brand_api.tests.base import BrandTestCase, make_user
from contact_api.models import Consent, Contact, ContactList, Suppression
from contact_api.services.importing import import_contacts
from KReachBackend.core.addresses import normalize_phone

# Example numbers only: the repository is public.
PHONE, PHONE_2 = "+8801812345678", "+8801812345679"
CONSENT = {"channels": ["email", "sms"], "source": "Shop counter"}


class PhoneTests(SimpleTestCase):
    def test_local_and_international_forms_are_one_number(self):
        for raw in (
                "01812345678", "01812-345678", "8801812345678",
                "+880 1812 345678", "008801812345678"):
            self.assertEqual(normalize_phone(raw, "BD")[0], PHONE, raw)

    def test_lost_leading_zero_is_repaired_only_on_request(self):
        with self.assertRaises(ValueError):
            normalize_phone("1812345678", "BD")
        self.assertEqual(
            normalize_phone("1812345678", "BD", add_leading_zero=True),
            (PHONE, True))

    def test_north_american_numbers_need_no_leading_one(self):
        self.assertEqual(
            normalize_phone("2015550123", "US")[0], "+12015550123")

    def test_junk_is_refused(self):
        for raw in ("8.80181E+12", "0181234", "01812345678 ext 2", "call me"):
            with self.assertRaises(ValueError, msg=raw):
                normalize_phone(raw, "BD")


class ContactTestCase(BrandTestCase):
    def add(self, who="editor", brand=None, **data):
        self.act_as(who)
        return self.client.post(
            self.url("contacts/", brand), data, format="json")

    def run_import(self, text=None, commit=True, **extra):
        data = {
            "channels": ["sms", "email"], "source": "Shop counter",
            "confirmed": True, "commit": commit, **extra}
        if text is not None:
            data["text"] = text
        self.act_as("editor")
        return self.client.post(
            self.url("contacts/import/"), data,
            format="multipart" if "file" in data else "json")

    def suppress(self, addresses, who="editor", brand=None):
        self.act_as(who)
        return self.client.post(
            self.url("suppressions/", brand), {"addresses": addresses},
            format="json")

    def contacts(self, **query):
        self.act_as("viewer")
        return self.client.get(self.url("contacts/"), query).data["results"]


class ContactApiTests(ContactTestCase):
    def test_create_normalises_and_records_consent(self):
        response = self.add(
            name="Rina", phone="01812345678", email="Rina@Example.test",
            consent={"channels": ["sms"], "source": "Form"})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["phone"], PHONE)
        self.assertEqual(response.data["email"], "rina@example.test")
        self.assertEqual(response.data["sms_status"], "ok")
        self.assertEqual(response.data["email_status"], "no_consent")
        self.assertEqual(
            Consent.objects.get().confirmed_by, self.users["editor"])

    def test_needs_an_address_and_no_duplicates(self):
        self.assertEqual(self.add(name="Nobody").status_code, 400)
        self.add(phone=PHONE)
        response = self.add(phone="01812345678")
        self.assertIn("phone", response.data["errors"])
        self.assertEqual(
            self.add("outsider", self.other, phone=PHONE).status_code, 201)

    def test_changed_number_needs_permission_again(self):
        contact = self.add(
            phone=PHONE, consent={"channels": ["sms"], "source": "Form"}).data
        response = self.client.patch(
            self.url(f"contacts/{contact['id']}/"), {"phone": PHONE_2},
            format="json")
        self.assertEqual(response.data["sms_status"], "no_consent")

    def test_roles_and_isolation(self):
        contact = self.add(phone=PHONE).data
        self.assertEqual(self.add("viewer", phone=PHONE_2).status_code, 403)
        self.assertEqual(self.run_import("x").status_code, 200)
        self.act_as("outsider")
        self.assertEqual(
            self.client.get(self.url("contacts/")).status_code, 404)
        under_own = self.url(f"contacts/{contact['id']}/", self.other)
        self.assertEqual(self.client.get(under_own).status_code, 404)
        self.assertEqual(self.client.delete(under_own).status_code, 404)

    def test_search_and_list_filter(self):
        first = self.add(name="Rina", phone=PHONE).data
        self.add(name="Karim", phone=PHONE_2)
        contact_list = self.client.post(
            self.url("contact-lists/"), {"name": "VIP"}).data
        target = f"contact-lists/{contact_list['id']}/"
        self.client.post(
            self.url(target + "add-contacts/"),
            {"contact_ids": [first["id"]]}, format="json")
        self.assertEqual(len(self.contacts(search="kar")), 1)
        found = self.contacts(list=contact_list["id"])
        self.assertEqual([c["name"] for c in found], ["Rina"])
        self.assertEqual(found[0]["lists"], [contact_list["id"]])
        self.assertEqual(
            self.client.get(self.url(target)).data["contact_count"], 1)

    def test_list_refuses_another_brands_contacts(self):
        foreign = self.add("outsider", self.other, phone=PHONE).data
        self.act_as("editor")
        created = self.client.post(
            self.url("contact-lists/"), {"name": "VIP"}).data
        response = self.client.post(
            self.url(f"contact-lists/{created['id']}/add-contacts/"),
            {"contact_ids": [foreign["id"]]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.client.post(
                self.url("contact-lists/"), {"name": "vip"}).status_code, 400)

    def test_list_queries_do_not_grow(self):
        self.add(phone=PHONE)
        self.act_as("viewer")
        with CaptureQueriesContext(connection) as one:
            self.client.get(self.url("contacts/"))
        self.add(phone=PHONE_2)
        self.act_as("viewer")
        with CaptureQueriesContext(connection) as two:
            self.client.get(self.url("contacts/"))
        self.assertEqual(len(one), len(two))


class ImportTests(ContactTestCase):
    FILE = ("name,phone,email\nRina,01812345678,rina@example.test\n"
            "Karim,01812345679,\n")

    def test_preview_writes_nothing_and_matches_the_import(self):
        preview = self.run_import(self.FILE, commit=False).data
        self.assertEqual(Contact.objects.count(), 0)
        done = self.run_import(self.FILE).data
        self.assertEqual({**preview, "committed": True}, done)
        self.assertEqual(done["created"], 2)
        self.assertEqual(Consent.objects.count(), 3)

    def test_same_file_twice_makes_no_duplicates(self):
        self.run_import(self.FILE)
        again = self.run_import(self.FILE).data
        self.assertEqual(
            (again["created"], again["updated"], again["unchanged"]),
            (0, 0, 2))
        self.assertEqual(Contact.objects.count(), 2)

    def test_only_blank_fields_are_filled(self):
        self.add(name="Rina Akter", phone=PHONE)
        result = self.run_import(self.FILE).data
        self.assertEqual(result["updated"], 1)
        contact = Contact.objects.get(phone=PHONE)
        self.assertEqual(
            (contact.name, contact.email),
            ("Rina Akter", "rina@example.test"))

    def test_row_errors(self):
        self.add(phone=PHONE)
        self.add(email="karim@example.test")
        result = self.run_import(
            "phone,email\n12,\n,\n01812345679,\n01812345679,\n"
            f"{PHONE},karim@example.test\n1812345670,\n").data
        self.assertEqual(
            [e["line"] for e in result["errors"]], [2, 5, 6, 7])
        self.assertEqual(result["created"], 1)

    def test_pasted_text_without_header_and_leading_zero(self):
        result = self.run_import(
            "Rina;1812345678\n\nkarim@example.test\n",
            add_leading_zero=True).data
        self.assertEqual(result["created"], 2, result)
        self.assertEqual(result["leading_zero_added"], 1)
        self.assertEqual(Contact.objects.get(phone=PHONE).name, "Rina")

    def test_xlsx_with_numeric_cells_and_bom_csv(self):
        book = Workbook()
        book.active.append(["Mobile", "Name"])
        book.active.append([8801812345678, "Rina"])
        content = io.BytesIO()
        book.save(content)
        content.seek(0)
        content.name = "contacts.xlsx"
        response = self.run_import(file=content)
        self.assertEqual(response.data["created"], 1, response.data)
        csv_file = io.BytesIO(f"\ufeffphone\n{PHONE_2}\n".encode())
        csv_file.name = "contacts.csv"
        self.assertEqual(self.run_import(file=csv_file).data["created"], 1)

    def test_permission_must_be_confirmed(self):
        response = self.run_import(self.FILE, confirmed=False)
        self.assertIn("confirmed", response.data["errors"])
        self.assertEqual(Contact.objects.count(), 0)

    def test_form_upload_without_commit_is_only_a_preview(self):
        csv_file = io.BytesIO(self.FILE.encode())
        csv_file.name = "contacts.csv"
        self.act_as("editor")
        response = self.client.post(
            self.url("contacts/import/"),
            {"file": csv_file, "channels": "sms", "source": "x",
             "confirmed": "true"}, format="multipart")
        self.assertFalse(response.data["committed"], response.data)
        self.assertEqual(Contact.objects.count(), 0)

    def test_into_a_list_of_this_brand_only(self):
        foreign = ContactList.objects.create(brand=self.other, name="Theirs")
        response = self.run_import(self.FILE, list_id=foreign.pk)
        self.assertIn("list_id", response.data["errors"])
        mine = ContactList.objects.create(brand=self.brand, name="Mine")
        self.run_import(self.FILE, list_id=mine.pk)
        self.assertEqual(mine.contacts.count(), 2)

    def test_queries_do_not_grow_with_rows(self):
        def count(prefix):
            rows = "\n".join(
                f"{prefix}{n}@example.test" for n in range(50))
            with CaptureQueriesContext(connection) as queries:
                self.run_import(rows)
            return len(queries)

        small = self.run_import("a@example.test")
        self.assertEqual(small.status_code, 200)
        with CaptureQueriesContext(connection) as one:
            self.run_import("b@example.test")
        self.assertEqual(len(one), count("c"))


class SuppressionTests(ContactTestCase):
    def test_survives_deleting_and_importing_again(self):
        self.run_import(ImportTests.FILE)
        response = self.suppress("01812345678, rina@example.test\nnonsense")
        self.assertEqual(
            (response.data["added"], response.data["invalid_count"]), (2, 1))
        contact = Contact.objects.get(phone=PHONE)
        self.act_as("editor")
        self.client.delete(self.url(f"contacts/{contact.pk}/"))
        result = self.run_import(ImportTests.FILE).data
        self.assertEqual((result["created"], result["suppressed"]), (1, 1))
        rina = self.contacts(search="rina")[0]
        self.assertEqual(
            (rina["sms_status"], rina["email_status"]),
            ("suppressed", "suppressed"))

    def test_one_brand_only(self):
        self.add(phone=PHONE, consent={"channels": ["sms"], "source": "x"})
        self.suppress(PHONE, "outsider", self.other)
        self.assertEqual(self.contacts()[0]["sms_status"], "ok")

    def test_only_an_admin_removes_with_a_reason_kept(self):
        self.suppress(PHONE)
        self.assertEqual(self.suppress(PHONE).data["existing"], 1)
        entry = Suppression.objects.get()
        target = self.url(f"suppressions/{entry.pk}/remove/")
        self.act_as("sender")
        self.assertEqual(
            self.client.post(target, {"reason": "x"}).status_code, 403)
        self.act_as("admin")
        self.assertEqual(self.client.post(target, {}).status_code, 400)
        self.assertEqual(
            self.client.post(target, {"reason": "Asked"}).status_code, 200)
        self.assertEqual(
            self.client.post(target, {"reason": "Again"}).status_code, 400)
        self.assertEqual(
            self.client.get(self.url("suppressions/")).data["count"], 0)
        self.assertEqual(self.client.get(
            self.url("suppressions/"), {"removed": "true"}).data["count"], 1)
        self.assertEqual(self.suppress(PHONE).data["added"], 1)

    def test_bulk_file(self):
        upload = io.BytesIO(f"phone\n{PHONE}\n{PHONE_2}\n".encode())
        upload.name = "optouts.csv"
        self.act_as("editor")
        response = self.client.post(
            self.url("suppressions/"), {"file": upload}, format="multipart")
        self.assertEqual(response.data["added"], 2, response.data)


class SuppressionFileTests(ContactTestCase):
    def upload(self, content, name, **extra):
        content.name = name
        self.act_as("editor")
        return self.client.post(
            self.url("suppressions/"), {"file": content, **extra},
            format="multipart").data

    def test_names_are_not_reported_as_bad_numbers(self):
        for text in (
                f"name,phone\nRina,{PHONE}\nKarim,12\n",
                f"Rina,{PHONE}\nKarim,12\n"):
            Suppression.objects.all().delete()
            result = self.upload(io.BytesIO(text.encode()), "out.csv")
            self.assertEqual(
                (result["added"], result["invalid_count"]), (1, 1), text)
            self.assertEqual(
                result["invalid"][0]["line"], text.count("\n"))

    def test_a_row_with_no_address_is_reported(self):
        result = self.upload(
            io.BytesIO(f"{PHONE}\nRina\n".encode()), "out.csv")
        self.assertEqual((result["added"], result["invalid_count"]), (1, 1))

    def test_lost_zero_in_a_workbook(self):
        book = Workbook()
        book.active.append(["phone"])
        book.active.append([1812345678])
        content = io.BytesIO()
        book.save(content)
        content.seek(0)
        result = self.upload(content, "out.xlsx", add_leading_zero="true")
        self.assertEqual(result["added"], 1, result)


class ConcurrentImportTests(TransactionTestCase):
    def test_two_imports_at_once_make_one_contact(self):
        brand = Brand.objects.create(name="Acme")
        user = make_user("importer")
        start, failures = threading.Barrier(2), []

        def run():
            try:
                start.wait(timeout=10)
                import_contacts(
                    brand=brand, rows=[(1, ["rina@example.test"])],
                    consent=CONSENT, by=user, commit=True)
            except Exception as error:
                failures.append(error)
            finally:
                connection.close()

        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(failures, [])
        self.assertEqual(Contact.objects.count(), 1)
