"""Tests for the JSON API: catalog, cart, checkout, tracking."""
from datetime import time as dt_time
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.catalog.models import Brand, Category, Product
from apps.orders.models import DeliverySlot, Order, Payment


class ApiSetup(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(name="Momo Junction", slug="momo-junction")
        cls.category = Category.objects.create(name="Dumplings", slug="dumplings")
        cls.momo = Product.objects.create(
            brand=cls.brand, category=cls.category,
            name="Chicken Momo", slug="chicken-momo", price=Decimal("180.00"),
        )
        cls.veg = Product.objects.create(
            brand=cls.brand, category=cls.category,
            name="Veg Momo", slug="veg-momo", price=Decimal("130.00"), is_veg=True,
        )
        cls.customer = User.objects.create_user(
            username="rita", password="Str0ng-Passw0rd!", email="rita@example.com",
            phone="9841000001", address="Kalanki, Kathmandu",
        )
        cls.slot = DeliverySlot.objects.create(
            date=timezone.localdate() + timezone.timedelta(days=1),
            start_time=dt_time(11, 0), end_time=dt_time(13, 0), capacity=20,
        )


class CatalogApiTests(ApiSetup):
    def test_products_list(self):
        response = self.client.get("/api/products/")
        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.data["results"]]
        self.assertIn("Chicken Momo", names)
        self.assertIn("Veg Momo", names)

    def test_veg_filter(self):
        response = self.client.get("/api/products/", {"brand": "momo-junction", "veg": "veg"})
        names = [item["name"] for item in response.data["results"]]
        self.assertEqual(names, ["Veg Momo"])

    def test_price_filter(self):
        response = self.client.get("/api/products/", {"brand": "momo-junction", "min_price": "150"})
        names = [item["name"] for item in response.data["results"]]
        self.assertEqual(names, ["Chicken Momo"])

    def test_brands_list(self):
        response = self.client.get("/api/brands/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["name"], "Momo Junction")
        self.assertEqual(response.data["results"][0]["dish_count"], 2)

    def test_categories_list(self):
        response = self.client.get("/api/categories/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["slug"], "dumplings")


class CartApiTests(ApiSetup):
    def test_guest_add_and_totals(self):
        response = self.client.post("/api/cart/", {"action": "add", "product_id": self.momo.pk, "qty": 2})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["ok"])
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["subtotal"], "360.00")

        listing = self.client.get("/api/cart/")
        self.assertEqual(listing.data["count"], 2)
        # Rs 360 subtotal is below the free-delivery threshold → + Rs 100 fee
        self.assertEqual(listing.data["total"], "460.00")

    def test_update_qty(self):
        self.client.post("/api/cart/", {"action": "add", "product_id": self.veg.pk, "qty": 1})
        response = self.client.post("/api/cart/", {"action": "update", "ref": 0, "qty": 3})
        self.assertTrue(response.data["ok"])
        self.assertEqual(response.data["count"], 3)

    def test_remove_line(self):
        self.client.post("/api/cart/", {"action": "add", "product_id": self.veg.pk, "qty": 1})
        response = self.client.post("/api/cart/", {"action": "remove", "ref": 0})
        self.assertTrue(response.data["ok"])
        self.assertEqual(response.data["count"], 0)

    def test_unknown_product_rejected(self):
        response = self.client.post("/api/cart/", {"action": "add", "product_id": 99999})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["ok"])


class CheckoutApiTests(ApiSetup):
    def test_checkout_requires_login(self):
        self.client.post("/api/cart/", {"action": "add", "product_id": self.momo.pk, "qty": 1})
        response = self.client.post("/api/checkout/", {})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Order.objects.count(), 0)

    def test_cod_checkout_via_api(self):
        self.client.force_login(self.customer)
        self.client.post("/api/cart/", {"action": "add", "product_id": self.momo.pk, "qty": 2})
        response = self.client.post(
            "/api/checkout/",
            {
                "order_type": "delivery",
                "customer_name": "Rita Shrestha",
                "phone": "9841000001",
                "delivery_address": "Kalanki, Kathmandu",
                "slot": self.slot.pk,
                "payment_method": "cod",
            },
        )
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(number=response.data["order"]["number"])
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertEqual(order.subtotal, Decimal("360.00"))
        self.assertEqual(order.total, Decimal("460.00"))
        self.assertEqual(order.payment.method, Payment.Method.COD)
        self.assertEqual(order.payment.status, Payment.Status.PENDING)
        # success payload points the client at the tracking page
        self.assertIn(f"/orders/{order.number}/", response.data["redirect"]["tracking"])

    def test_checkout_with_empty_cart_fails(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            "/api/checkout/",
            {
                "order_type": "delivery",
                "customer_name": "Rita",
                "phone": "9841000001",
                "delivery_address": "Kalanki",
                "slot": self.slot.pk,
                "payment_method": "cod",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("cart is empty", response.data["message"].lower())


class TrackApiTests(ApiSetup):
    def test_track_own_order(self):
        order = Order.objects.create(
            number="PKWTEST010001", user=self.customer, customer_name="Rita",
            phone="9841000001", delivery_address="Kalanki",
            subtotal=Decimal("180.00"), total=Decimal("280.00"),
        )
        self.client.force_login(self.customer)
        response = self.client.get("/api/track/", {"number": order.number})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(response.data["payment_status"], None)

    def test_track_requires_number(self):
        self.client.force_login(self.customer)
        response = self.client.get("/api/track/")
        self.assertEqual(response.status_code, 400)

    def test_track_other_users_order_forbidden(self):
        other = User.objects.create_user(
            username="bipin", password="Str0ng-Passw0rd!", email="bipin@example.com"
        )
        order = Order.objects.create(
            number="PKWTEST010002", user=other, customer_name="Bipin",
            phone="9812000002", subtotal=Decimal("180.00"), total=Decimal("280.00"),
        )
        self.client.force_login(self.customer)
        response = self.client.get("/api/track/", {"number": order.number})
        self.assertEqual(response.status_code, 403)

    def test_slots_endpoint(self):
        response = self.client.get("/api/slots/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["slots"]), 1)
        self.assertEqual(response.data["slots"][0]["remaining"], 20)
