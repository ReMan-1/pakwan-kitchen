"""Tests for the chat assistant: intents, live DB answers, privacy, limits."""
import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.catalog.models import Brand, Category, Product
from apps.orders.models import Order, Promotion

User = get_user_model()


def post_message(client, message):
    return client.post(
        reverse("chat:message"),
        data=json.dumps({"message": message}),
        content_type="application/json",
    )


class ChatEndpointTests(TestCase):
    def setUp(self):
        self.client = Client()
        brand = Brand.objects.create(name="Momo Junction", slug="momo-junction")
        category = Category.objects.create(name="Dumplings", slug="dumplings")
        self.momo = Product.objects.create(
            brand=brand,
            category=category,
            name="Chicken Momo",
            slug="chicken-momo",
            price=180,
            is_veg=False,
        )

    def test_start_greets_with_chips(self):
        response = self.client.get(reverse("chat:start"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["reply"])
        self.assertTrue(data["chips"])

    def test_menu_answer_has_live_price(self):
        data = post_message(self.client, "what momo do you have?").json()
        self.assertTrue(data["ok"])
        self.assertIn("180", data["reply"])
        self.assertIn("Chicken Momo", data["reply"])
        self.assertTrue(data["cards"])

    def test_menu_excludes_sold_out_dishes(self):
        self.momo.is_available = False
        self.momo.save(update_fields=["is_available"])
        data = post_message(self.client, "show me the menu").json()
        self.assertNotIn("Chicken Momo", data["reply"])

    def test_veg_filter(self):
        data = post_message(self.client, "veg only").json()
        self.assertNotIn("Chicken Momo", data["reply"])

    def test_price_intent(self):
        data = post_message(self.client, "how much is chicken momo?").json()
        self.assertIn("Rs. 180", data["reply"])
        self.assertIn("Chicken Momo", data["reply"])

    def test_promo_intent_lists_real_codes(self):
        Promotion.objects.create(
            code="MOMO50",
            name="Momo 50",
            discount_type=Promotion.DiscountType.FIXED,
            discount_value=50,
            min_subtotal=300,
        )
        data = post_message(self.client, "any promo codes?").json()
        self.assertIn("MOMO50", data["reply"])
        self.assertIn("Rs. 50", data["reply"])

    def test_delivery_fee_comes_from_settings(self):
        from django.conf import settings

        data = post_message(self.client, "delivery charge?").json()
        self.assertIn(f"Rs. {settings.DELIVERY_FEE:.0f}", data["reply"])
        self.assertIn(f"Rs. {settings.FREE_DELIVERY_ABOVE:.0f}", data["reply"])

    def test_fallback_offers_chips(self):
        data = post_message(self.client, "what is the meaning of life?").json()
        self.assertTrue(data["reply"])
        self.assertTrue(data["chips"])

    def test_rate_limit_returns_429(self):
        response = None
        for _ in range(25):
            response = post_message(self.client, "hi")
        self.assertEqual(response.status_code, 429)


class ChatTrackingTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="rita", email="rita@example.com", password="Str0ng-Passw0rd!"
        )
        self.other = User.objects.create_user(
            username="bipin", email="bipin@example.com", password="Str0ng-Passw0rd!"
        )
        self.order = Order.objects.create(
            number="PKW2611150099",
            user=self.user,
            customer_name="Rita",
            phone="9841000001",
        )

    def test_anonymous_is_asked_to_log_in(self):
        data = post_message(self.client, "track PKW2611150099").json()
        self.assertIn("Log in", data["reply"])
        self.assertNotIn("customer_name", data["reply"])

    def test_owner_gets_live_status(self):
        self.client.force_login(self.user)
        data = post_message(self.client, "where is my order PKW2611150099?").json()
        self.assertIn("New", data["reply"])
        self.assertIn(self.order.number, data["reply"])
        self.assertTrue(data.get("link"))

    def test_other_users_order_is_refused(self):
        self.client.force_login(self.other)
        data = post_message(self.client, "track PKW2611150099").json()
        self.assertIn("isn't linked", data["reply"])

    def test_track_without_number_uses_latest(self):
        self.client.force_login(self.user)
        data = post_message(self.client, "track my order").json()
        self.assertIn("PKW2611150099", data["reply"])

    def test_unknown_number(self):
        data = post_message(self.client, "track PKW9999999999").json()
        self.assertIn("couldn't find", data["reply"])
