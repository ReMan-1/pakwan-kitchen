"""Dashboard tests: rider live-position reporting (real GPS pipeline).

Covers the security and validation rules of the rider_position endpoint —
the customer-facing tracking map reads exactly these stored values.
"""
import json

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.orders.models import Delivery, Order


def make_user(username, role, password="Test@12345"):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@pakwan.com.np",
        password=password,
    )
    user.role = role
    user.save()
    return user


def make_order(user, number, status=Order.Status.DISPATCHED):
    return Order.objects.create(
        number=number,
        user=user,
        customer_name=user.get_full_name() or user.username,
        phone="9851234567",
        delivery_address="Baneshwor, Kathmandu",
        status=status,
    )


class RiderPositionTests(TestCase):
    def setUp(self):
        self.customer = make_user("cust", User.Roles.CUSTOMER)
        self.rider = make_user("rider", User.Roles.RIDER)
        self.other_rider = make_user("rider2", User.Roles.RIDER)
        self.url = reverse("rider_position")

    def test_anonymous_is_redirected(self):
        response = self.client.post(self.url, data="{}", content_type="application/json")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_customer_role_is_forbidden(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.url, data="{}", content_type="application/json")
        self.assertEqual(response.status_code, 403)

    def test_rider_reports_position_on_active_run(self):
        order = make_order(self.customer, "TEST1000001")
        delivery = Delivery.objects.create(order=order, rider=self.rider)
        self.client.force_login(self.rider)
        response = self.client.post(
            self.url,
            data=json.dumps({"lat": 27.712345, "lon": 85.312345}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["number"], order.number)
        delivery.refresh_from_db()
        self.assertAlmostEqual(delivery.rider_lat, 27.712345, places=6)
        self.assertAlmostEqual(delivery.rider_lon, 85.312345, places=6)
        self.assertIsNotNone(delivery.rider_reported_at)

    def test_invalid_coordinates_rejected(self):
        order = make_order(self.customer, "TEST1000002")
        Delivery.objects.create(order=order, rider=self.rider)
        self.client.force_login(self.rider)
        response = self.client.post(
            self.url,
            data=json.dumps({"lat": 999, "lon": 85.31}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_rider_without_active_run_gets_404(self):
        self.client.force_login(self.other_rider)
        response = self.client.post(
            self.url,
            data=json.dumps({"lat": 27.7, "lon": 85.3}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_status_json_exposes_rider_position(self):
        order = make_order(self.customer, "TEST1000003")
        Delivery.objects.create(
            order=order,
            rider=self.rider,
            rider_lat=27.71,
            rider_lon=85.31,
        )
        self.client.force_login(self.customer)
        response = self.client.get(reverse("orders:status_json", args=[order.number]))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["rider_position"]["lat"], 27.71)
        self.assertEqual(payload["rider_position"]["lon"], 85.31)


class DispatchPositionsTests(TestCase):
    """The dispatch board map reads only real reported positions."""

    def setUp(self):
        self.manager = make_user("boss", User.Roles.ADMIN)
        self.customer = make_user("cust2", User.Roles.CUSTOMER)
        self.rider_a = make_user("riderA", User.Roles.RIDER)
        self.rider_b = make_user("riderB", User.Roles.RIDER)
        self.url = reverse("dispatch_positions")

    def test_anonymous_is_redirected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_rider_role_is_forbidden(self):
        self.client.force_login(self.rider_a)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_manager_sees_only_reported_positions(self):
        reported_order = make_order(self.customer, "TESTDISP001")
        reported_order.delivery_lat = 27.715
        reported_order.delivery_lon = 85.325
        reported_order.save(update_fields=["delivery_lat", "delivery_lon"])
        reported = Delivery.objects.create(
            order=reported_order,
            rider=self.rider_a,
            rider_lat=27.701,
            rider_lon=85.301,
        )
        silent_order = make_order(self.customer, "TESTDISP002")
        silent = Delivery.objects.create(order=silent_order, rider=self.rider_b)

        self.client.force_login(self.manager)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        payload = response.json()

        self.assertEqual(payload["active"], 2)
        self.assertEqual(payload["reporting"], 1)
        self.assertAlmostEqual(payload["kitchen"]["lat"], 27.7360, places=4)
        self.assertAlmostEqual(payload["kitchen"]["lon"], 85.3025, places=4)

        by_id = {row["delivery_id"]: row for row in payload["riders"]}
        self.assertEqual(by_id[reported.pk]["lat"], 27.701)
        self.assertEqual(by_id[reported.pk]["lon"], 85.301)
        self.assertEqual(by_id[reported.pk]["destination_lat"], 27.715)
        self.assertEqual(by_id[reported.pk]["destination_lon"], 85.325)
        self.assertIsNone(by_id[silent.pk]["lat"])
        self.assertIsNone(by_id[silent.pk]["lon"])
        self.assertIsNone(by_id[silent.pk]["destination_lat"])

    def test_finished_runs_are_excluded(self):
        order = make_order(self.customer, "TESTDISP003", status=Order.Status.DELIVERED)
        Delivery.objects.create(
            order=order,
            rider=self.rider_a,
            status=Delivery.Status.DELIVERED,
            rider_lat=27.7,
            rider_lon=85.3,
        )
        self.client.force_login(self.manager)
        payload = self.client.get(self.url).json()
        self.assertEqual(payload["riders"], [])
        self.assertEqual(payload["reporting"], 0)
