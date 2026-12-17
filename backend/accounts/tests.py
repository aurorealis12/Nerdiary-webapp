import io
import shutil
import tempfile
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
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

    # Fixed here, so a tunnel address in backend/.env does not change the link.
    @override_settings(FRONTEND_URL="http://localhost:5173")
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


class ProfileApiTests(APITestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.user = User.objects.create_user("alice", "alice@example.com", PASSWORD)
        self.client.force_authenticate(self.user)
        self.url = reverse("auth-me")

    def image(self, name="me.png", image_format="PNG", padding=b""):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, image_format)
        content_type = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif"}[image_format]
        return SimpleUploadedFile(name, buffer.getvalue() + padding, content_type)

    def patch(self, **data):
        return self.client.patch(self.url, data, format="multipart")

    def avatar_name(self):
        self.user.refresh_from_db()
        return self.user.avatar.name

    def test_avatar_upload(self):
        response = self.patch(avatar=self.image("holiday photo.png"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("/media/avatars/", response.data["avatar"])
        self.assertNotIn("holiday", response.data["avatar"])  # random file name
        self.assertTrue(default_storage.exists(self.avatar_name()))
        self.assertEqual(self.client.get(self.url).data["avatar"], response.data["avatar"])

    def test_jpeg_is_accepted(self):
        self.assertEqual(self.patch(avatar=self.image("me.jpg", "JPEG")).status_code, 200)

    def test_extension_comes_from_the_image_format(self):
        # Django accepts only image extensions, but they need not match what is inside.
        self.assertEqual(self.patch(avatar=self.image("me.png", "JPEG")).status_code, 200)
        self.assertTrue(self.avatar_name().endswith(".jpg"), self.avatar_name())
        self.assertEqual(self.patch(avatar=self.image("me.webp", "PNG")).status_code, 200)
        self.assertTrue(self.avatar_name().endswith(".png"), self.avatar_name())

    def test_bad_files_are_rejected(self):
        gif = self.patch(avatar=self.image("me.gif", "GIF"))
        fake = self.patch(avatar=SimpleUploadedFile("me.png", b"not an image", "image/png"))
        big = self.patch(avatar=self.image(padding=b"0" * (2 * 1024 * 1024)))
        for response in (gif, fake, big):
            self.assertEqual(response.status_code, 400)
            self.assertIn("avatar", response.data)
        self.assertEqual(self.avatar_name(), "")

    def test_replaced_and_removed_files_are_deleted(self):
        self.patch(avatar=self.image())
        first = self.avatar_name()
        self.patch(avatar=self.image())
        second = self.avatar_name()
        self.assertNotEqual(first, second)
        self.assertFalse(default_storage.exists(first))
        self.assertTrue(default_storage.exists(second))

        response = self.patch(remove_avatar="true")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["avatar"])
        self.assertFalse(default_storage.exists(second))

    def test_country_can_change_without_touching_the_photo(self):
        self.patch(avatar=self.image())
        name = self.avatar_name()
        response = self.patch(country="Polska")
        self.assertEqual(response.data["country"], "Polska")
        self.assertEqual(self.avatar_name(), name)

    def test_name_and_email_cannot_be_changed(self):
        self.patch(username="hacker", email="hacker@example.com", is_staff="true")
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.email, self.user.is_staff), ("alice", "alice@example.com", False))

    def test_guest_cannot_update(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.patch(country="X").status_code, 403)



class PasswordChangeTests(APITestCase):
    def setUp(self):
        cache.clear()  # resets throttle counters between tests
        self.user = User.objects.create_user("alice", "alice@example.com", PASSWORD)
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("auth-password-change")

    def change(self, current=PASSWORD, new="Nowe-Haslo-2026!"):
        return self.client.post(self.url, {"current_password": current, "new_password": new}, format="json")

    def test_guest_cannot_change(self):
        self.client.logout()
        self.assertEqual(self.change().status_code, 403)

    def test_change_keeps_this_session_and_ends_others(self):
        other_device = APIClient()
        other_device.login(username="alice", password=PASSWORD)
        response = self.change()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("email", response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Nowe-Haslo-2026!"))
        self.assertEqual(self.client.get(reverse("auth-me")).status_code, 200)
        self.assertEqual(other_device.get(reverse("auth-me")).status_code, 403)

    def test_wrong_current_password(self):
        response = self.change(current="zle-haslo")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["current_password"], ["Obecne hasło jest nieprawidłowe."])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_weak_password_is_rejected(self):
        response = self.change(new="123")
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data)

    def test_same_password_is_rejected(self):
        response = self.change(new=PASSWORD)
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data)

    def test_change_is_throttled(self):
        for _ in range(10):
            self.change(current="zle-haslo")
        self.assertEqual(self.change().status_code, 429)


class UsernameChangeTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("alice", "alice@example.com", PASSWORD)
        User.objects.create_user("Bob", "bob@example.com", PASSWORD)
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("auth-username-change")

    def change(self, username, current=PASSWORD):
        return self.client.post(self.url, {"username": username, "current_password": current}, format="json")

    def test_guest_cannot_change(self):
        self.client.logout()
        self.assertEqual(self.change("alicja").status_code, 403)

    def test_change(self):
        response = self.change("alicja")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "alicja")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "alicja")
        # Still logged in, and the profile is under the new name only.
        self.assertEqual(self.client.get(reverse("auth-me")).data["username"], "alicja")
        self.assertEqual(self.client.get(reverse("user-profile", args=["alicja"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("user-profile", args=["alice"])).status_code, 404)
        # The new name logs in.
        self.assertTrue(APIClient().login(username="alicja", password=PASSWORD))

    def test_taken_name_ignores_case(self):
        response = self.change("bob")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["username"], ["Użytkownik o tej nazwie już istnieje."])

    def test_own_name_in_other_case_is_allowed(self):
        self.assertEqual(self.change("Alice").status_code, 200)

    def test_same_name_is_rejected(self):
        self.assertEqual(self.change("alice").status_code, 400)

    def test_invalid_name_is_rejected(self):
        self.assertEqual(self.change("ala ma kota").status_code, 400)
        self.assertEqual(self.change("x" * 151).status_code, 400)

    def test_wrong_current_password(self):
        response = self.change("alicja", current="zle-haslo")
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "alice")

    def test_change_is_throttled(self):
        for _ in range(10):
            self.change("alicja", current="zle-haslo")
        self.assertEqual(self.change("alicja").status_code, 429)
