from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

User = get_user_model()
PASSWORD = "Zielony-Smok-4821"


class AuthApiTests(APITestCase):
    def setUp(self):
        cache.clear()  # resets throttle counters between tests
        self.client = APIClient(enforce_csrf_checks=True)

    def post(self, name, data=None):
        """POST with a fresh CSRF token (login rotates it)."""
        token = self.client.get(reverse("auth-csrf")).data["csrfToken"]
        return self.client.post(reverse(name), data or {}, format="json", HTTP_X_CSRFTOKEN=token)

    def registration(self, **changes):
        data = {"username": "alice", "email": "alice@example.com", "password": PASSWORD}
        return {**data, **changes}

    def create_user(self, **changes):
        return User.objects.create_user(**self.registration(**changes))

    def me(self):
        return self.client.get(reverse("auth-me"))

    def test_register_hashes_password_and_logs_in(self):
        response = self.post("auth-register", self.registration(email="Alice@Example.com"))
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.data)
        user = User.objects.get(username="alice")
        self.assertEqual(user.email, "alice@example.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(self.me().status_code, 200)

    def test_register_cannot_grant_admin_rights(self):
        response = self.post("auth-register", self.registration(is_staff=True, is_superuser=True))
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="alice")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_register_rejects_weak_password(self):
        response = self.post("auth-register", self.registration(password="12345678"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)
        self.assertFalse(User.objects.exists())

    def test_register_rejects_duplicates_ignoring_case(self):
        self.create_user()
        response = self.post(
            "auth-register", self.registration(username="ALICE", email="ALICE@example.com")
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)
        self.assertIn("email", response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_register_and_login_require_csrf_token(self):
        for name in ("auth-register", "auth-login"):
            response = self.client.post(reverse(name), self.registration(), format="json")
            self.assertEqual(response.status_code, 403, name)
        self.assertFalse(User.objects.exists())

    def test_login_and_me(self):
        self.create_user()
        response = self.post("auth-login", {"username": "alice", "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.me().data["username"], "alice")

    def test_failed_logins_look_the_same(self):
        self.create_user()
        wrong = self.post("auth-login", {"username": "alice", "password": "wrong"})
        unknown = self.post("auth-login", {"username": "nobody", "password": "wrong"})
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(wrong.data, unknown.data)

    def test_inactive_user_cannot_log_in(self):
        user = self.create_user()
        user.is_active = False
        user.save()
        response = self.post("auth-login", {"username": "alice", "password": PASSWORD})
        self.assertEqual(response.status_code, 400)

    def test_login_is_throttled(self):
        data = {"username": "alice", "password": "wrong"}
        for _ in range(10):
            self.assertEqual(self.post("auth-login", data).status_code, 400)
        self.assertEqual(self.post("auth-login", data).status_code, 429)

    def test_me_requires_login(self):
        self.assertEqual(self.me().status_code, 403)

    def test_logout_requires_csrf_and_ends_session(self):
        self.create_user()
        self.post("auth-login", {"username": "alice", "password": PASSWORD})
        self.assertEqual(self.client.post(reverse("auth-logout")).status_code, 403)
        self.assertEqual(self.me().status_code, 200)
        self.assertEqual(self.post("auth-logout").status_code, 204)
        self.assertEqual(self.me().status_code, 403)

    def test_home_stays_public(self):
        self.assertEqual(self.client.get(reverse("home-data")).status_code, 200)

    # Polish messages

    def test_error_messages_are_in_polish(self):
        self.create_user()
        duplicate = self.post("auth-register", self.registration(username="ALICE", email="x@example.com"))
        self.assertEqual(duplicate.data["username"], ["Użytkownik o tej nazwie już istnieje."])
        duplicate = self.post("auth-register", self.registration(username="bob"))
        self.assertEqual(duplicate.data["email"], ["Konto z tym adresem e-mail już istnieje."])
        weak = self.post("auth-register", self.registration(username="bob", email="b@example.com", password="123"))
        self.assertEqual(weak.status_code, 400)
        self.assertNotIn("This password", " ".join(weak.data["password"]))
        login = self.post("auth-login", {"username": "alice", "password": "wrong"})
        self.assertEqual(login.data["detail"], "Nieprawidłowa nazwa użytkownika lub hasło.")

    # Password reset

    def reset_link_parts(self):
        """uid and token from the link in the last email."""
        body = mail.outbox[-1].body
        link = next(word for word in body.split() if "/reset-hasla?" in word)
        query = parse_qs(urlparse(link).query)
        return query["uid"][0], query["token"][0]

    def confirm_reset(self, uid, token, password="Nowe-Haslo-7734"):
        return self.post(
            "auth-password-reset-confirm", {"uid": uid, "token": token, "password": password}
        )

    def test_reset_request_sends_email_with_link(self):
        self.create_user()
        response = self.post("auth-password-reset", {"email": "ALICE@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["alice@example.com"])
        self.assertIn("http://localhost:5173/reset-hasla?", mail.outbox[0].body)

    def test_reset_request_does_not_reveal_unknown_or_inactive_accounts(self):
        unknown = self.post("auth-password-reset", {"email": "nobody@example.com"})
        self.create_user(is_active=False)
        inactive = self.post("auth-password-reset", {"email": "alice@example.com"})
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.data, inactive.data)

    def test_reset_request_rejects_invalid_email(self):
        self.assertEqual(self.post("auth-password-reset", {"email": "not-an-email"}).status_code, 400)

    def test_reset_request_is_throttled(self):
        statuses = [
            self.post("auth-password-reset", {"email": "nobody@example.com"}).status_code
            for _ in range(6)
        ]
        self.assertEqual(statuses[:5], [200] * 5)
        self.assertEqual(statuses[5], 429)

    def test_reset_changes_password_once_and_ends_old_sessions(self):
        user = self.create_user()
        other_device = APIClient()
        other_device.force_login(user)
        self.post("auth-password-reset", {"email": "alice@example.com"})
        uid, token = self.reset_link_parts()

        response = self.confirm_reset(uid, token)
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Nowe-Haslo-7734"))
        self.assertEqual(other_device.get(reverse("auth-me")).status_code, 403)
        self.assertEqual(self.post("auth-login", {"username": "alice", "password": PASSWORD}).status_code, 400)
        self.assertEqual(
            self.post("auth-login", {"username": "alice", "password": "Nowe-Haslo-7734"}).status_code, 200
        )
        # The same link cannot be used twice.
        self.assertEqual(self.confirm_reset(uid, token, "Jeszcze-Inne-5521").status_code, 400)

    def test_reset_rejects_bad_token_and_bad_uid(self):
        user = self.create_user()
        self.post("auth-password-reset", {"email": "alice@example.com"})
        uid, token = self.reset_link_parts()
        self.assertEqual(self.confirm_reset(uid, "wrong-token").status_code, 400)
        self.assertEqual(self.confirm_reset("!!!", token).status_code, 400)
        response = self.confirm_reset("MTIzNDU2", token)  # an id that does not exist
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["non_field_errors"], ["Link do zresetowania hasła jest nieprawidłowy lub wygasł."]
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    def test_reset_rejects_weak_password_and_keeps_the_link_valid(self):
        self.create_user()
        self.post("auth-password-reset", {"email": "alice@example.com"})
        uid, token = self.reset_link_parts()
        weak = self.confirm_reset(uid, token, "12345678")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.data)
        self.assertEqual(self.confirm_reset(uid, token).status_code, 200)

