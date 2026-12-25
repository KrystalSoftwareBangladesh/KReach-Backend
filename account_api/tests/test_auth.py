import threading
import time
from unittest import mock

from django.core.cache import cache
from django.db import connections
from django.test import TransactionTestCase, override_settings

from rest_framework.test import APITestCase

from account_api.models import User
from account_api.services import auth as auth_service

PASSWORD = "a-long-test-passphrase"
COOKIE = "kreach_refresh"
LOGIN, REFRESH, LOGOUT, ME = (
    f"/api/v1/auth/{name}/"
    for name in ("login", "refresh", "logout", "me"))


@override_settings(FRONTEND_ORIGINS=["http://app.example.test"])
class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()  # login throttle counters
        self.user = User.objects.create_user("staff@example.test", PASSWORD)

    def sign_in(self, email="staff@example.test", password=PASSWORD, **extra):
        return self.client.post(
            LOGIN, {"email": email, "password": password}, format="json",
            **extra)

    def token(self):
        return self.client.cookies[COOKIE].value

    def test_login_keeps_refresh_token_in_http_only_cookie(self):
        response = self.sign_in(email="STAFF@example.test")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"access", "user"})
        cookie = response.cookies[COOKIE]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/api/v1/auth/")
        self.assertNotIn(cookie.value, response.content.decode())

    def test_me_needs_access_token(self):
        self.assertEqual(self.client.get(ME).status_code, 401)
        access = self.sign_in().data["access"]
        response = self.client.get(
            ME, HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.data["email"], "staff@example.test")

    def test_wrong_password_and_inactive_look_the_same(self):
        wrong = self.sign_in(password="nope")
        self.user.is_active = False
        self.user.save()
        inactive = self.sign_in()
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(inactive.status_code, 401)
        self.assertEqual(wrong.data, inactive.data)
        self.assertNotIn(COOKIE, inactive.cookies)

    def test_login_field_errors(self):
        response = self.client.post(LOGIN, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data["errors"]), {"email", "password"})

    def refresh_with(self, token):
        self.client.cookies[COOKIE] = token
        return self.client.post(REFRESH).status_code

    def rotate_once(self):
        """Sign in and refresh; return (old token, new token)."""
        self.sign_in()
        old = self.token()
        response = self.client.post(REFRESH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"access"})
        self.assertNotEqual(self.token(), old)
        return old, self.token()

    @override_settings(REFRESH_REUSE_SECONDS=0)
    def test_refresh_token_stops_working_once_used(self):
        old, _ = self.rotate_once()
        self.assertEqual(self.refresh_with(old), 401)

    def test_old_token_works_again_briefly_if_the_new_one_was_lost(self):
        old, lost = self.rotate_once()
        self.assertEqual(self.refresh_with(old), 200)
        replacement = self.token()
        self.assertEqual(self.refresh_with(lost), 401)
        self.assertEqual(self.refresh_with(replacement), 200)

    def test_allowance_ends_after_its_window(self):
        old, _ = self.rotate_once()
        later = time.time() + 11
        with mock.patch(
                "account_api.services.auth.time.time", return_value=later):
            self.assertEqual(self.refresh_with(old), 401)

    def test_reuse_does_not_extend_the_window(self):
        old, _ = self.rotate_once()
        start = time.time()
        with mock.patch(
                "account_api.services.auth.time.time",
                return_value=start + 8):
            self.assertEqual(self.refresh_with(old), 200)
        with mock.patch(
                "account_api.services.auth.time.time",
                return_value=start + 12):
            self.assertEqual(self.refresh_with(old), 401)

    def test_old_token_refused_once_the_new_one_has_been_used(self):
        old, _ = self.rotate_once()
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(self.refresh_with(old), 401)

    def test_signing_out_ends_the_allowance(self):
        old, _ = self.rotate_once()
        self.client.post(LOGOUT)
        self.assertEqual(self.refresh_with(old), 401)

    def test_signing_out_with_the_old_token_ends_the_new_one(self):
        old, new = self.rotate_once()
        self.client.cookies[COOKIE] = old
        self.client.post(LOGOUT)
        self.assertEqual(self.refresh_with(new), 401)
        self.assertEqual(self.refresh_with(old), 401)

    def test_refresh_without_or_with_bad_cookie(self):
        self.assertEqual(self.client.post(REFRESH).status_code, 401)
        self.client.cookies[COOKIE] = "rubbish"
        self.assertEqual(self.client.post(REFRESH).status_code, 401)

    def test_refresh_refused_after_deactivation_delete_or_new_password(self):
        def deactivate(user):
            user.is_active = False
            user.save()

        def change_password(user):
            user.set_password("another-long-passphrase")
            user.save()

        for change in (deactivate, change_password, User.delete):
            with self.subTest(change=change.__name__):
                cache.clear()
                User.objects.all().delete()
                user = User.objects.create_user(
                    "staff@example.test", PASSWORD)
                self.sign_in()
                change(user)
                self.assertEqual(
                    self.client.post(REFRESH).status_code, 401)

    def test_logout_revokes_the_token(self):
        self.sign_in()
        token = self.token()
        response = self.client.post(LOGOUT)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies[COOKIE].value, "")
        self.client.cookies[COOKIE] = token
        self.assertEqual(self.client.post(REFRESH).status_code, 401)

    def test_logout_without_session_succeeds(self):
        self.assertEqual(self.client.post(LOGOUT).status_code, 204)

    def test_other_origins_are_refused(self):
        bad = "https://evil.example.test"
        self.assertEqual(self.sign_in(HTTP_ORIGIN=bad).status_code, 403)
        self.assertEqual(
            self.sign_in(HTTP_ORIGIN="http://app.example.test").status_code,
            200)
        self.assertEqual(
            self.client.post(REFRESH, HTTP_ORIGIN=bad).status_code, 403)
        self.assertEqual(
            self.client.post(LOGOUT, HTTP_ORIGIN=bad).status_code, 403)

    def test_login_is_rate_limited(self):
        for _ in range(10):
            self.sign_in(password="nope")
        response = self.sign_in()
        self.assertEqual(response.status_code, 429)
        self.assertFalse(response.data["success"])

    def test_forged_forwarded_header_does_not_reset_the_limit(self):
        for number in range(10):
            self.sign_in(
                password="nope", HTTP_X_FORWARDED_FOR=f"10.0.0.{number}")
        self.assertEqual(
            self.sign_in(HTTP_X_FORWARDED_FOR="10.0.1.1").status_code, 429)


class ConcurrentRefreshTests(TransactionTestCase):
    def test_two_requests_with_one_token_leave_one_live_session(self):
        cache.clear()
        user = User.objects.create_user("staff@example.test", PASSWORD)
        _, token = auth_service.sign_in(
            request=None, email=user.email, password=PASSWORD)
        results = []

        def use():
            try:
                results.append(str(auth_service.rotate(str(token))[1]))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=use) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(len(results), 2)
        working = 0
        for result in results:
            try:
                auth_service.rotate(result)
                working += 1
            except auth_service.AuthenticationFailed:
                pass
        self.assertEqual(working, 1)
