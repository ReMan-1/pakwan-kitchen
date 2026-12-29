"""Catalog tests: home hero, brand showcase, featured products and menu search behaviour."""
from datetime import datetime
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone as django_timezone

from .models import Brand, Category, Product, Review


class HomeHeroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Category.objects.create(name="Dumplings", slug="dumplings")

    def test_hero_copy_and_search_form(self):
        response = self.client.get(reverse("catalog:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fresh, Hot & Crisp", html=True)
        self.assertContains(response, "Restaurant-Quality Meals,")
        self.assertContains(response, 'placeholder="Search kitchens or dishes..."')
        self.assertContains(response, "Search")

    def test_hero_quick_chips_and_free_delivery_use_real_data(self):
        response = self.client.get(reverse("catalog:home"))
        self.assertContains(response, "?category=dumplings")
        self.assertContains(
            response, f"Free delivery over Rs. {settings.FREE_DELIVERY_ABOVE:,.0f}"
        )

    def test_hero_service_status_follows_settings_hours(self):
        tz = django_timezone.get_current_timezone()
        with patch(
            "apps.catalog.views.timezone.localtime",
            return_value=datetime(2026, 11, 17, 12, 0, tzinfo=tz),
        ):
            response = self.client.get(reverse("catalog:home"))
            self.assertContains(response, "Open now")
        with patch(
            "apps.catalog.views.timezone.localtime",
            return_value=datetime(2026, 11, 17, 23, 0, tzinfo=tz),
        ):
            response = self.client.get(reverse("catalog:home"))
            self.assertContains(response, "Closed now")


class HomeBrandShowcaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(
            name="Momo Junction",
            slug="momo-junction",
            tagline="Hand-pleated dumplings, three ways",
            image_url="/static/img/seed/u1496116218417.jpg",
        )
        category = Category.objects.create(name="Dumplings", slug="dumplings")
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
        self.assertContains(response, "Hand-pleated dumplings, three ways")
        self.assertContains(response, "1 dish")
        self.assertContains(
            response, reverse("catalog:brand_detail", args=[self.brand.slug])
        )


class HomeFeaturedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        cls.brand = Brand.objects.create(name="Momo Junction", slug="momo-junction")
        cls.category = Category.objects.create(name="Dumplings", slug="dumplings")
        cls.user = User.objects.create_user(username="taster", password="test-pass-123")
        cls.product = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Chicken Momo",
            slug="chicken-momo",
            price="180.00",
            is_featured=True,
        )
        Review.objects.create(product=cls.product, user=cls.user, rating=4, is_approved=True)

    def test_featured_card_shows_real_rating_and_count(self):
        response = self.client.get(reverse("catalog:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Featured today")
        self.assertContains(response, "Chicken Momo")
        self.assertContains(response, '<span class="card-badge">Featured</span>')
        self.assertContains(response, "★ 4.0")
        self.assertContains(response, "(1)")
        self.assertContains(response, "Rs. 180")


class MenuSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(name="Momo Junction", slug="momo-junction")
        cls.category = Category.objects.create(name="Dumplings", slug="dumplings")
        cls.product = Product.objects.create(
            brand=cls.brand,
            category=cls.category,
            name="Chicken Momo",
            slug="chicken-momo",
            price="180.00",
        )

    def test_search_by_dish_name(self):
        response = self.client.get(reverse("catalog:menu"), {"q": "momo"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Chicken Momo")

    def test_search_by_kitchen_name(self):
        response = self.client.get(reverse("catalog:menu"), {"q": "junction"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Chicken Momo")

    def test_search_with_no_match(self):
        response = self.client.get(reverse("catalog:menu"), {"q": "sushi"})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Chicken Momo")
