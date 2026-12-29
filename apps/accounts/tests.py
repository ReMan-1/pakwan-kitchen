"""Tests for registration, login, password reset and role gating."""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

User = get_user_model()


class RegistrationTests(TestCase):
    def test_register_creates_customer(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "rita",
                "email": "rita@example.com",
                "first_name": "Rita",
                "last_name": "Tamang",
                "phone": "9841000001",
                "address": "Kalanki, Kathmandu",
                "password1": "Str0ng-Passw0rd!",
                "password2": "Str0ng-Passw0rd!",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="rita")
        self.assertEqual(user.role, User.Roles.CUSTOMER)
        self.assertTrue(user.is_authenticated)

    def test_duplicate_email_rejected(self):
        User.objects.create_user(
            username="a", email="dup@example.com", password="Str0ng-Passw0rd!"
        )
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "b",
                "email": "dup@example.com",
                "password1": "Str0ng-Passw0rd!",
                "password2": "Str0ng-Passw0rd!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="b").exists())


class RoleGateTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.customer = User.objects.create_user(
            username="cust",
            email="cust@example.com",
            password="Str0ng-Passw0rd!",
            role=User.Roles.CUSTOMER,
        )
        self.kitchen = User.objects.create_user(
            username="chef",
            email="chef@example.com",
            password="Str0ng-Passw0rd!",
            role=User.Roles.KITCHEN,
        )
        self.admin = User.objects.create_user(
            username="boss",
            email="boss@example.com",
            password="Str0ng-Passw0rd!",
            role=User.Roles.ADMIN,
        )

    def test_anonymous_redirects_to_login(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_customer_cannot_open_kitchen(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("kitchen_queue"))
        self.assertEqual(response.status_code, 403)

    def test_kitchen_cannot_open_manage(self):
        self.client.force_login(self.kitchen)
        response = self.client.get(reverse("manage_overview"))
        self.assertEqual(response.status_code, 403)

    def test_admin_opens_manage(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("manage_overview"))
        self.assertEqual(response.status_code, 200)


class PasswordResetTests(TestCase):
    """The forgot-password flow: request → signed email link → set new password."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="rita",
            email="rita@example.com",
            password="Old-Password-99",
            first_name="Rita",
            role=User.Roles.CUSTOMER,
        )

    def _start_reset(self):
        """Ask for a reset for rita.

        Returns (form_url, original_link): the GET on the emailed token URL is
        redirected by Django to the referer-safe `/set-password/` form URL.
        """
        response = self.client.post(
            reverse("accounts:password_reset"), {"email": self.user.email}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(r"http://testserver(/accounts/reset/.+/)", mail.outbox[0].body)
        self.assertIsNotNone(match, "reset email must contain the confirm link")
        original_link = match.group(1)
        first = self.client.get(original_link, follow=True)
        self.assertContains(first, "Choose a new password")
        return first.request["PATH_INFO"], original_link

    def test_request_sends_signed_link(self):
        self._start_reset()
        self.assertIn("rita@example.com", mail.outbox[0].to)
        self.assertIn("reset", mail.outbox[0].subject.lower())

    def test_unknown_email_gets_same_response_without_email(self):
        response = self.client.post(
            reverse("accounts:password_reset"), {"email": "ghost@example.com"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)  # no enumeration: same done page, no mail

    def test_full_reset_flow_changes_password(self):
        form_url, _ = self._start_reset()

        response = self.client.post(
            form_url, {"new_password1": "Fresh-Password-77", "new_password2": "Fresh-Password-77"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("reset/done/", response["Location"])

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Fresh-Password-77"))
        self.assertFalse(self.user.check_password("Old-Password-99"))

    def test_reused_link_is_rejected(self):
        form_url, original_link = self._start_reset()
        self.client.post(
            form_url, {"new_password1": "Fresh-Password-77", "new_password2": "Fresh-Password-77"}
        )
        response = self.client.get(original_link)
        self.assertContains(response, "Link expired")
        # and the password cannot be set again through the dead link
        self.client.post(
            original_link, {"new_password1": "Second-Try-88", "new_password2": "Second-Try-88"}
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Fresh-Password-77"))

    def test_weak_password_rejected(self):
        form_url, _ = self._start_reset()
        response = self.client.post(
            form_url, {"new_password1": "12345678", "new_password2": "12345678"}
        )
        self.assertEqual(response.status_code, 200)  # form re-renders with errors
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Password-99"))

    def test_login_page_links_to_reset(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "password-reset")
