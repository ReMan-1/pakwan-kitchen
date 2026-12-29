"""Rider delivery flow: access gates, assignment rules, hand-off transitions.

Complements tests.py (order lifecycle) — here the focus is the Delivery model
and DeliveryService: who may see what, when an order can be handed to a rider,
the ASSIGNED -> PICKED_UP -> DELIVERED / FAILED flow, and COD settlement.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User

from .models import Delivery, Order, Payment
from .services import DeliveryService, OrderService

from .tests import TestData


class RiderDispatchTests(TestData):
    """Everything management and riders can (and cannot) do with deliveries."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.rider_a = User.objects.create_user(
            username="rider_a", password="Str0ng-Passw0rd!", email="rider_a@example.com",
            role=User.Roles.RIDER, phone="9810000001",
        )
        cls.rider_b = User.objects.create_user(
            username="rider_b", password="Str0ng-Passw0rd!", email="rider_b@example.com",
            role=User.Roles.RIDER, phone="9810000002",
        )
        cls.manager = User.objects.create_user(
            username="manager", password="Str0ng-Passw0rd!", email="manager@example.com",
            role=User.Roles.ADMIN, phone="9810000003",
        )

    # -- helpers ------------------------------------------------------------
    def _make_order(self):
        order = Order.objects.create(
            number=OrderService.generate_number(),
            user=self.customer,
            customer_name="Rita",
            phone="9841000001",
            delivery_address="Kalanki",
            subtotal=Decimal("360.00"),
            total=Decimal("460.00"),
        )
        order.items.create(
            product=self.momo,
            product_name="Chicken Momo",
            brand_name="Momo Junction",
            unit_price=Decimal("180.00"),
            quantity=2,
            line_total=Decimal("360.00"),
        )
        Payment.objects.create(order=order, method=Payment.Method.COD, amount=order.total)
        return order

    def _dispatched_order(self):
        order = self._make_order()
        for status in (
            Order.Status.ACCEPTED,
            Order.Status.PREPARING,
            Order.Status.READY,
            Order.Status.DISPATCHED,
        ):
            OrderService.transition(order, status)
        return order

    def _login(self, user):
        client = Client()
        client.force_login(user)
        return client

    # -- access control -----------------------------------------------------
    def test_rider_home_gating(self):
        self.assertEqual(self._login(self.customer).get(reverse("rider_home")).status_code, 403)
        anon = Client()
        response = anon.get(reverse("rider_home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        self.assertEqual(self._login(self.rider_a).get(reverse("rider_home")).status_code, 200)

    def test_dispatch_board_gating(self):
        self.assertEqual(self._login(self.rider_a).get(reverse("dispatch_board")).status_code, 403)
        self.assertEqual(self._login(self.kitchen).get(reverse("dispatch_board")).status_code, 403)
        self.assertEqual(self._login(self.manager).get(reverse("dispatch_board")).status_code, 200)

    def test_rider_sees_only_own_runs(self):
        order_a = self._dispatched_order()
        order_b = self._dispatched_order()
        DeliveryService.assign(order_a, self.rider_a)
        DeliveryService.assign(order_b, self.rider_b)
        response = self._login(self.rider_a).get(reverse("rider_home"))
        self.assertContains(response, order_a.number)
        self.assertNotContains(response, order_b.number)

    def test_rider_cannot_advance_someone_elses_run(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        response = self._login(self.rider_b).post(
            reverse("rider_action", kwargs={"pk": delivery.pk}), {"action": "pick_up"}
        )
        self.assertEqual(response.status_code, 403)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, Delivery.Status.ASSIGNED)

    # -- assignment rules ----------------------------------------------------
    def test_assign_requires_dispatched_order(self):
        order = self._make_order()  # still NEW
        with self.assertRaises(ValidationError) as ctx:
            DeliveryService.assign(order, self.rider_a)
        self.assertIn("dispatched", str(ctx.exception))

    def test_assign_rejects_non_rider(self):
        order = self._dispatched_order()
        with self.assertRaises(ValidationError) as ctx:
            DeliveryService.assign(order, self.customer)
        self.assertIn("not a rider", str(ctx.exception))

    def test_assign_rejects_double_booking(self):
        order = self._dispatched_order()
        DeliveryService.assign(order, self.rider_a)
        with self.assertRaises(ValidationError):
            DeliveryService.assign(order, self.rider_b)

    def test_dispatch_assign_view_assigns_rider(self):
        order = self._dispatched_order()
        response = self._login(self.manager).post(
            reverse("dispatch_assign", kwargs={"pk": order.pk}),
            {"rider_id": self.rider_a.pk},
        )
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.delivery.rider, self.rider_a)
        self.assertEqual(order.delivery.status, Delivery.Status.ASSIGNED)

    def test_dispatch_assign_view_requires_rider_choice(self):
        order = self._dispatched_order()
        response = self._login(self.manager).post(
            reverse("dispatch_assign", kwargs={"pk": order.pk}), {"rider_id": ""}
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Delivery.objects.filter(order=order).exists())

    # -- hand-off flow --------------------------------------------------------
    def test_full_flow_settles_cod(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        DeliveryService.transition(delivery, Delivery.Status.PICKED_UP)
        self.assertIsNotNone(delivery.picked_up_at)
        DeliveryService.transition(delivery, Delivery.Status.OUT_FOR_DELIVERY)
        DeliveryService.transition(delivery, Delivery.Status.DELIVERED)
        delivery.refresh_from_db()
        self.assertIsNotNone(delivery.delivered_at)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.DELIVERED)
        self.assertEqual(order.payment.status, Payment.Status.PAID)
        self.assertIsNotNone(order.payment.paid_at)

    def test_illegal_delivery_transition_rejected(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        with self.assertRaises(ValidationError):
            DeliveryService.transition(delivery, Delivery.Status.DELIVERED)  # skipped PICKED_UP

    def test_rider_actions_advance_via_view(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        self._login(self.rider_a).post(
            reverse("rider_action", kwargs={"pk": delivery.pk}), {"action": "pick_up"}
        )
        self._login(self.rider_a).post(
            reverse("rider_action", kwargs={"pk": delivery.pk}),
            {"action": "out_for_delivery"},
        )
        response = self._login(self.rider_a).post(
            reverse("rider_action", kwargs={"pk": delivery.pk}), {"action": "deliver"}
        )
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.DELIVERED)
        self.assertEqual(order.payment.status, Payment.Status.PAID)

    # -- failure and reassignment ---------------------------------------------
    def test_failed_run_becomes_reassignable(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        DeliveryService.transition(delivery, Delivery.Status.PICKED_UP)
        DeliveryService.transition(delivery, Delivery.Status.FAILED, notes="No answer at door")
        self.assertEqual(delivery.status, Delivery.Status.FAILED)
        self.assertIn(order.number, [o.number for o in DeliveryService.unassigned_orders()])
        DeliveryService.assign(order, self.rider_b)
        delivery.refresh_from_db()
        self.assertEqual(delivery.rider, self.rider_b)
        self.assertEqual(delivery.status, Delivery.Status.ASSIGNED)
        self.assertIsNone(delivery.picked_up_at)
        self.assertEqual(order.status, Order.Status.DISPATCHED)

    def test_delivered_order_not_reassignable(self):
        order = self._dispatched_order()
        delivery = DeliveryService.assign(order, self.rider_a)
        DeliveryService.transition(delivery, Delivery.Status.PICKED_UP)
        DeliveryService.transition(delivery, Delivery.Status.OUT_FOR_DELIVERY)
        DeliveryService.transition(delivery, Delivery.Status.DELIVERED)
        with self.assertRaises(ValidationError):
            DeliveryService.assign(order, self.rider_b)
