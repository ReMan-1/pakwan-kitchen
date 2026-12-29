"""End-to-end tests: pricing, cart, promos, checkout, slots, workflow, inventory."""
import re
from datetime import time as dt_time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Brand, Category, Option, OptionGroup, Product
from apps.inventory.models import Ingredient, RecipeLine, StockMovement
from apps.inventory import services as inventory

from .models import Cart, DeliverySlot, Order, Payment, Promotion
from .services import CartService, OrderService, PromoService


class TestData(TestCase):
    """Minimal but realistic catalog used by every test."""

    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="rita",
            password="Str0ng-Passw0rd!",
            email="rita@example.com",
            phone="9841000001",
            address="Kalanki, Kathmandu",
        )
        cls.kitchen = User.objects.create_user(
            username="chef", password="Str0ng-Passw0rd!", role=User.Roles.KITCHEN
        )
        cls.brand = Brand.objects.create(name="Momo Junction", slug="momo-junction")
        cls.category = Category.objects.create(name="Dumplings", slug="dumplings")

        cls.momo = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Chicken Momo",
            slug="chicken-momo",
            price=Decimal("180.00"),
            prep_minutes=15,
        )
        cls.veg_momo = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Veg Momo",
            slug="veg-momo",
            price=Decimal("130.00"),
            is_veg=True,
        )
        cls.premium = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Jhol Momo Platter",
            slug="jhol-momo-platter",
            price=Decimal("1600.00"),
        )

        cls.spice_group = OptionGroup.objects.create(name="Spice Level", is_required=True, max_select=1)
        cls.mild = Option.objects.create(group=cls.spice_group, name="Mild", is_default=True)
        cls.hot = Option.objects.create(group=cls.spice_group, name="Extra Hot", price_delta=Decimal("30"))
        cls.momo.option_groups.add(cls.spice_group)

        cls.addon_group = OptionGroup.objects.create(name="Add-Ons", max_select=2)
        cls.achar = Option.objects.create(group=cls.addon_group, name="Extra Achar", price_delta=Decimal("20"))
        cls.momo.option_groups.add(cls.addon_group)

        cls.slot = DeliverySlot.objects.create(
            date=timezone.localdate() + timezone.timedelta(days=1),
            start_time=dt_time(11, 0),
            end_time=dt_time(13, 0),
            capacity=20,
        )

        cls.promo_10 = Promotion.objects.create(
            code="WELCOME10",
            name="10% welcome",
            discount_type=Promotion.DiscountType.PERCENT,
            discount_value=Decimal("10"),
            max_discount=Decimal("200"),
        )
        cls.promo_50 = Promotion.objects.create(
            code="MOMO50",
            name="Rs 50 off",
            discount_type=Promotion.DiscountType.FIXED,
            discount_value=Decimal("50"),
            min_subtotal=Decimal("300"),
        )
        cls.promo_dead = Promotion.objects.create(
            code="OLDCODE",
            name="Expired",
            discount_type=Promotion.DiscountType.PERCENT,
            discount_value=Decimal("99"),
            is_active=False,
        )

        cls.flour = Ingredient.objects.create(name="Flour", unit="kg", current_stock=Decimal("50"), reorder_level=Decimal("10"))
        cls.chicken = Ingredient.objects.create(name="Chicken", unit="kg", current_stock=Decimal("40"), reorder_level=Decimal("8"))
        RecipeLine.objects.create(product=cls.momo, ingredient=cls.flour, qty_per_serving=Decimal("0.08"))
        RecipeLine.objects.create(product=cls.momo, ingredient=cls.chicken, qty_per_serving=Decimal("0.15"))

    def login_customer(self):
        client = Client()
        client.force_login(self.customer)
        return client


class PricingTests(TestData):
    def test_unit_price_recomputes_from_db(self):
        price = CartService.validate_options(self.momo, [self.hot.id, self.achar.id])
        unit = sum(o.price_delta for o in price) + self.momo.price
        self.assertEqual(unit, Decimal("230.00"))

    def test_unknown_option_rejected(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            CartService.validate_options(self.momo, [999999])

    def test_required_group_autofilled_with_default(self):
        options = CartService.validate_options(self.momo, [])  # quick add, no options
        self.assertEqual([o.id for o in options], [self.mild.id])

    def test_free_delivery_above_threshold(self):
        request = self.client_factory()
        CartService.add(request, self.premium, [], 1)
        totals = CartService.totals(request)
        self.assertEqual(totals["delivery_fee"], Decimal("0"))
        self.assertEqual(totals["total"], Decimal("1600.00"))

    def client_factory(self):
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        request.session = self._session()
        request.user = self.customer
        return request

    def _session(self):
        from importlib import import_module

        engine = import_module("django.contrib.sessions.backends.db")
        return engine.SessionStore()


class PromoTests(TestData):
    def test_percent_with_cap(self):
        promo, discount, error = PromoService.validate("WELCOME10", Decimal("1000"))
        self.assertFalse(error)
        self.assertEqual(discount, Decimal("100"))

    def test_percent_cap_applies(self):
        promo, discount, error = PromoService.validate("WELCOME10", Decimal("5000"))
        self.assertFalse(error)
        self.assertEqual(discount, Decimal("200"))  # capped

    def test_fixed_requires_min_subtotal(self):
        promo, discount, error = PromoService.validate("MOMO50", Decimal("200"))
        self.assertTrue(error)
        self.assertIn("Rs. 300", error)

    def test_inactive_code_rejected(self):
        promo, discount, error = PromoService.validate("OLDCODE", Decimal("5000"))
        self.assertTrue(error)

    def test_usage_limit(self):
        promo = self.promo_50
        promo.usage_limit = 1
        promo.times_used = 1
        promo.save()
        _, _, error = PromoService.validate("MOMO50", Decimal("500"))
        self.assertTrue(error)


class CheckoutFlowTests(TestData):
    def test_cod_checkout_creates_order_and_payment(self):
        client = self.login_customer()
        client.post(reverse("orders:cart_add"), {"product_id": self.momo.pk, "qty": 2, "option_ids": [self.hot.id]})
        response = client.post(
            reverse("orders:checkout"),
            {
                "order_type": "delivery",
                "customer_name": "Rita Tamang",
                "phone": "9841000001",
                "delivery_address": "Kalanki, Kathmandu",
                "slot": self.slot.pk,
                "payment_method": "cod",
                "notes": "ring the bell",
                "save_details": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get(customer_name="Rita Tamang")
        self.assertRegex(order.number, r"^PKW\d{10}$")
        # 2 × (180 + 30) + Rs.100 delivery
        self.assertEqual(order.subtotal, Decimal("420.00"))
        self.assertEqual(order.total, Decimal("520.00"))
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.first().options_text, "Extra Hot")
        payment = order.payment
        self.assertEqual(payment.method, Payment.Method.COD)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        # cart emptied, slot booked
        cart = Cart.objects.get(user=self.customer)
        self.assertEqual(cart.items.count(), 0)
        self.assertEqual(self.slot.booked_count(), 1)

    def test_slot_capacity_blocks_overbooking(self):
        client = self.login_customer()
        self.slot.capacity = 1
        self.slot.save()
        checkout_data = {
            "order_type": "delivery",
            "customer_name": "Rita",
            "phone": "9841000001",
            "delivery_address": "Kalanki",
            "slot": self.slot.pk,
            "payment_method": "cod",
        }

        def add_to_cart():
            client.post(reverse("orders:cart_add"), {"product_id": self.veg_momo.pk, "qty": 1})

        add_to_cart()
        self.assertEqual(client.post(reverse("orders:checkout"), checkout_data).status_code, 302)
        add_to_cart()
        response = client.post(reverse("orders:checkout"), checkout_data)
        self.assertEqual(response.status_code, 200)  # form re-rendered with error
        self.assertEqual(Order.objects.count(), 1)

    def test_guest_cannot_checkout(self):
        client = Client()
        response = client.get(reverse("orders:checkout"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])


class WorkflowTests(TestData):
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

    def test_illegal_transition_rejected(self):
        order = self._make_order()
        with self.assertRaises(ValidationError):
            OrderService.transition(order, Order.Status.READY)

    def test_preparing_consumes_inventory(self):
        order = self._make_order()
        OrderService.transition(order, Order.Status.ACCEPTED)
        OrderService.transition(order, Order.Status.PREPARING, actor=self.kitchen)
        self.assertEqual(order.status, Order.Status.PREPARING)
        self.assertIsNotNone(order.inventory_consumed_at)
        self.assertEqual(order.eta_minutes, 25)  # max prep 15 + 10
        self.flour.refresh_from_db()
        self.chicken.refresh_from_db()
        self.assertEqual(self.flour.current_stock, Decimal("49.84"))  # 50 - 2×0.08
        self.assertEqual(self.chicken.current_stock, Decimal("39.70"))  # 40 - 2×0.15
        self.assertEqual(
            StockMovement.objects.filter(reference=order.number, reason=StockMovement.Reasons.ORDER).count(), 2
        )

    def test_cancel_after_preparing_restocks(self):
        order = self._make_order()
        OrderService.transition(order, Order.Status.ACCEPTED)
        OrderService.transition(order, Order.Status.PREPARING)
        OrderService.transition(order, Order.Status.CANCELLED)
        self.chicken.refresh_from_db()
        self.assertEqual(self.chicken.current_stock, Decimal("40"))
        self.assertIsNone(order.inventory_consumed_at)

    def test_delivered_marks_cod_paid(self):
        order = self._make_order()
        for status in (
            Order.Status.ACCEPTED,
            Order.Status.PREPARING,
            Order.Status.READY,
            Order.Status.DISPATCHED,
            Order.Status.OUT_FOR_DELIVERY,
            Order.Status.DELIVERED,
        ):
            OrderService.transition(order, status)
        order.refresh_from_db()
        self.assertEqual(order.payment.status, Payment.Status.PAID)
        self.assertIsNotNone(order.payment.paid_at)

    def test_insufficient_stock_blocks_preparing(self):
        self.chicken.current_stock = Decimal("0.05")
        self.chicken.save()
        order = self._make_order()
        OrderService.transition(order, Order.Status.ACCEPTED)
        with self.assertRaises(ValidationError) as ctx:
            OrderService.transition(order, Order.Status.PREPARING)
        self.assertIn("Insufficient stock", str(ctx.exception))
        # order is untouched (rolled back to accepted)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.ACCEPTED)


class InventoryAvailabilityTests(TestData):
    def test_stock_zero_disables_product_and_restock_reenables(self):
        self.flour.current_stock = Decimal("0.16")  # exactly 2 servings
        self.flour.save()
        order = Order.objects.create(
            number=OrderService.generate_number(),
            user=self.customer,
            customer_name="R",
            phone="9841000001",
            subtotal=Decimal("360.00"),
            total=Decimal("460.00"),
        )
        order.items.create(
            product=self.momo, product_name="Chicken Momo", brand_name="Momo Junction",
            unit_price=Decimal("180.00"), quantity=2, line_total=Decimal("360.00"),
        )
        OrderService.transition(order, Order.Status.ACCEPTED)
        OrderService.transition(order, Order.Status.PREPARING)
        self.flour.refresh_from_db()
        self.assertEqual(self.flour.current_stock, Decimal("0.00"))
        self.momo.refresh_from_db()
        self.assertFalse(self.momo.is_available)

        inventory.restock_ingredient(self.flour, Decimal("5"))
        self.momo.refresh_from_db()
        self.assertTrue(self.momo.is_available)


class ReviewTests(TestData):
    def test_customer_can_review_once(self):
        client = self.login_customer()
        url = reverse("catalog:product_detail", kwargs={"pk": self.momo.pk})
        response = client.post(url, {"rating": 5, "comment": "Best momo in town"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.momo.reviews.filter(user=self.customer).count(), 1)

        # updating the same review does not duplicate
        client.post(url, {"rating": 4, "comment": "Updated"})
        self.assertEqual(self.momo.reviews.filter(user=self.customer).count(), 1)


class OrderAgainTests(TestData):
    """The 'Order again' button rebuilds a past order's cart."""

    def _make_past_order(self):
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
            product_name=self.momo.name,
            brand_name=self.momo.brand.name,
            unit_price=self.momo.price,
            quantity=2,
            options_text="Extra Hot",
            line_total=self.momo.price * 2,
        )
        return order

    def test_rebuilds_cart_with_options(self):
        order = self._make_past_order()
        self.client.force_login(self.customer)
        response = self.client.post(reverse("orders:order_again", kwargs={"number": order.number}))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("orders:cart"))
        cart = Cart.objects.get(user=self.customer)
        self.assertEqual(cart.items.count(), 1)
        line = cart.items.first()
        self.assertEqual(line.product, self.momo)
        self.assertEqual(line.quantity, 2)
        self.assertEqual(
            sorted(o.name for o in line.options.all()),
            ["Extra Hot"],
        )

    def test_sold_out_dish_is_skipped_not_silently_dropped(self):
        order = self._make_past_order()
        self.momo.is_available = False
        self.momo.save(update_fields=["is_available"])
        self.client.force_login(self.customer)
        response = self.client.post(reverse("orders:order_again", kwargs={"number": order.number}), follow=True)
        messages = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("Not available" in m for m in messages))
        self.assertFalse(Cart.objects.filter(user=self.customer).exists() and Cart.objects.get(user=self.customer).items.exists())

    def test_other_users_order_is_forbidden(self):
        order = self._make_past_order()
        other = User.objects.create_user(
            username="bipin", email="bipin@example.com", password="Str0ng-Passw0rd!"
        )
        self.client.force_login(other)
        response = self.client.post(reverse("orders:order_again", kwargs={"number": order.number}))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirects_to_login(self):
        order = self._make_past_order()
        response = self.client.post(reverse("orders:order_again", kwargs={"number": order.number}))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
