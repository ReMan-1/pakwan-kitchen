
"""Catalog tests: homepage, brand showcase, featured products and menu search."""

from datetime import datetime
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone as django_timezone

from .models import Brand, Category, Product, Review


class HomeHeroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(
            name="Dumplings",
            slug="dumplings",
        )

    def test_current_hero_and_menu_link(self):
        response = self.client.get(reverse("catalog:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Good Food.")
        self.assertContains(response, "Made Memorable.")
        self.assertContains(response, reverse("catalog:menu"))

    def test_homepage_data_uses_real_settings(self):
        response = self.client.get(reverse("catalog:home"))

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["service"]["free_delivery_above"],
            f"{settings.FREE_DELIVERY_ABOVE:,.0f}",
        )

        self.assertIn(
            self.category,
            response.context["categories"],
        )

    def test_service_status_follows_settings_hours(self):
        tz = django_timezone.get_current_timezone()

        with patch(
            "apps.catalog.views.timezone.localtime",
            return_value=datetime(2026, 11, 17, 12, 0, tzinfo=tz),
        ):
            response = self.client.get(reverse("catalog:home"))
            self.assertTrue(response.context["service"]["is_open"])

        with patch(
            "apps.catalog.views.timezone.localtime",
            return_value=datetime(2026, 11, 17, 23, 0, tzinfo=tz),
        ):
            response = self.client.get(reverse("catalog:home"))
            self.assertFalse(response.context["service"]["is_open"])


class HomeBrandShowcaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(
            name="Momo Junction",
            slug="momo-junction",
            tagline="Hand-pleated dumplings, three ways",
            image_url="/static/img/seed/u1496116218417.jpg",
        )

        category = Category.objects.create(
            name="Dumplings",
            slug="dumplings",
        )

        Product.objects.create(
            brand=cls.brand,
            category=category,
            name="Chicken Momo",
            slug="chicken-momo",
            price="180.00",
        )

    def test_brand_tiles_show_real_counts_and_link(self):
        response = self.client.get(reverse("catalog:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "brand-showcase")
        self.assertContains(
            response,
            "Hand-pleated dumplings, three ways",
        )

        brand = response.context["brands"].get(pk=self.brand.pk)
        self.assertEqual(brand.dish_count, 1)

        self.assertContains(
            response,
            reverse("catalog:brand_detail", args=[self.brand.slug]),
        )


class HomeFeaturedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(
            name="Momo Junction",
            slug="momo-junction",
        )

        cls.category = Category.objects.create(
            name="Dumplings",
            slug="dumplings",
        )

        User = get_user_model()

        cls.user = User.objects.create_user(
            username="taster",
            password="test-pass-123",
        )

        cls.product = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Chicken Momo",
            slug="chicken-momo",
            price="180.00",
            is_featured=True,
        )

        Review.objects.create(
            product=cls.product,
            user=cls.user,
            rating=4,
            is_approved=True,
        )

    def test_featured_card_shows_real_rating_and_count(self):
        response = self.client.get(reverse("catalog:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Made for your appetite")
        self.assertContains(response, "Chicken Momo")
        self.assertContains(
            response,
            '<span class="card-badge">Featured</span>',
        )
        self.assertContains(response, "★ 4.0")
        self.assertContains(response, "(1)")
        self.assertContains(response, "Rs. 180")


class MenuSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(
            name="Momo Junction",
            slug="momo-junction",
        )

        cls.category = Category.objects.create(
            name="Dumplings",
            slug="dumplings",
        )

        cls.product = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Chicken Momo",
            slug="chicken-momo",
            price="180.00",
        )

    def test_search_by_dish_name(self):
        response = self.client.get(
            reverse("catalog:menu"),
            {"q": "momo"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Chicken Momo")

    def test_search_by_kitchen_name(self):
        response = self.client.get(
            reverse("catalog:menu"),
            {"q": "junction"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Chicken Momo")

    def test_search_with_no_match(self):
        response = self.client.get(
            reverse("catalog:menu"),
            {"q": "sushi"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Chicken Momo")
