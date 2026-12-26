from unittest import mock

from django.test import TestCase


class HealthTests(TestCase):
    def test_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_database_down(self):
        target = "KReachBackend.health.connection.cursor"
        with mock.patch(target, side_effect=OSError), \
                self.assertLogs("KReachBackend.health", "ERROR"):
            response = self.client.get("/health/")
        self.assertEqual(response.status_code, 503)


class ErrorShapeTests(TestCase):
    def test_unknown_url(self):
        response = self.client.get("/nope/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["success"], False)

    def test_wrong_method(self):
        response = self.client.get("/api/v1/auth/login/")
        self.assertEqual(response.status_code, 405)
        self.assertEqual(
            set(response.json()), {"success", "message", "errors"})

    def test_unexpected_error_hides_details(self):
        with mock.patch(
                "account_api.services.auth.authenticate",
                side_effect=RuntimeError("secret detail")), \
                self.assertLogs(
                    "KReachBackend.core.exceptions", "ERROR"):
            response = self.client.post(
                "/api/v1/auth/login/",
                {"email": "a@b.test", "password": "x"},
                content_type="application/json")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret detail", response.content.decode())
