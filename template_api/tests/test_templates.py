from django.test import SimpleTestCase

from brand_api.tests.base import BrandTestCase
from template_api.services import content, sms

EMAIL = {
    "channel": "email", "name": "News", "subject": "Hi {{first_name}}",
    "body": "<style>@media (max-width:600px){.a{width:100%!important}}"
            "html{scroll-behavior:smooth}</style>"
            "<table class=\"a\"><tr><td style=\"color:red\">"
            "{{full_name}} at {{brand}}</td></tr></table>",
}


class SmsCountTests(SimpleTestCase):
    def parts(self, text):
        return (sms.describe(text)["encoding"], sms.describe(text)["parts"])

    def test_limits(self):
        self.assertEqual(self.parts("a" * 160), ("GSM-7", 1))
        self.assertEqual(self.parts("a" * 161), ("GSM-7", 2))
        self.assertEqual(self.parts("€" * 81), ("GSM-7", 2))  # counts twice
        self.assertEqual(self.parts("আ" * 70), ("Unicode", 1))
        self.assertEqual(self.parts("আ" * 71), ("Unicode", 2))
        self.assertEqual(self.parts("😀" * 36), ("Unicode", 2))


class SafetyTests(SimpleTestCase):
    def test_scripts_and_handlers_are_removed(self):
        _, body = content.clean_content(
            "email", "s",
            '<script>alert(1)</script><p onclick="x()">Hi</p>'
            '<a href="javascript:alert(1)">go</a><iframe src="x"></iframe>')
        self.assertNotIn("alert", body)
        self.assertNotIn("onclick", body)
        self.assertNotIn("iframe", body)

    def test_unsafe_styles_are_refused(self):
        for css in (
                "@import url(//x)", "a{width:expression(1)}",
                "a{b:url(java/**/script:x)}", "@\\69mport 'x';"):
            with self.assertRaises(content.ValidationError, msg=css):
                content.clean_content(
                    "email", "s", f"<style>{css}</style><p>x</p>")

    def test_placeholders(self):
        for body in (
                "{{nope}}", '<a href="https://x.test/{{first_name}}">a</a>',
                "<style>a{color:{{brand}}}</style>x"):
            with self.assertRaises(content.ValidationError, msg=body):
                content.clean_content("email", "s", body)

    def test_values_are_escaped_and_filled_once(self):
        class Brand:
            name = "Acme"

        _, body = content.render(
            "email", "", "<p>{{full_name}}</p>",
            name="<b>{{brand}}</b>", brand=Brand)
        self.assertEqual(body, "<p>&lt;b&gt;{{brand}}&lt;/b&gt;</p>")
        _, text = content.render(
            "sms", "", "Hi {{first_name}} {x}", name="", brand=Brand)
        self.assertEqual(text, "Hi Customer {x}")


class TemplateApiTests(BrandTestCase):
    def create(self, data=EMAIL, who="editor", brand=None):
        self.act_as(who)
        return self.client.post(
            self.url("templates/", brand), data, format="json")

    def test_styles_and_media_queries_survive(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("@media", response.data["body"])
        self.assertIn('class="a"', response.data["body"])
        self.assertIn('style="color:red"', response.data["body"])

    def test_roles_names_and_isolation(self):
        template = self.create().data
        self.assertEqual(self.create(who="viewer").status_code, 403)
        self.assertEqual(self.create().status_code, 400)
        self.act_as("outsider")
        path = self.url(f"templates/{template['id']}/", self.other)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(
            self.client.get(self.url("templates/")).status_code, 404)

    def test_preview(self):
        self.act_as("viewer")
        response = self.client.post(self.url("templates/preview/"), {
            "channel": "sms", "body": "Hi {{first_name}}",
            "sample_name": "Rina Akter"}, format="json")
        self.assertEqual(response.data["body"], "Hi Rina")
        self.assertEqual(response.data["parts"], 1)
