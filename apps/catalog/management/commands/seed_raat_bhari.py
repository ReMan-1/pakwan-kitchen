"""Seed the RAAT BHARI Kitchen brand, categories, and products from menu_data.py."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.catalog.models import Brand, Category, Product

from ...menu_data import (
    RAAT_BHARI_BRAND,
    RAAT_BHARI_CATEGORIES,
    RAAT_BHARI_PRODUCTS,
    RAAT_BHARI_SPECIAL,
)


class Command(BaseCommand):
    help = "Seed Raat Bhari Kitchen brand, categories, and products."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete existing Raat Bhari data before seeding.",
        )

    def handle(self, *args, **options):
        if options["clear"]:
            Brand.objects.filter(slug="raat-bhari-kitchen").delete()
            self.stdout.write("Cleared existing Raat Bhari data.")

        with transaction.atomic():
            brand, created = Brand.objects.update_or_create(
                slug="raat-bhari-kitchen",
                defaults=RAAT_BHARI_BRAND,
            )
            action = "Created" if created else "Updated"
            self.stdout.write(f"{action} brand: {brand.name}")

            # Categories
            cat_map = {}
            for c in RAAT_BHARI_CATEGORIES:
                cat, _ = Category.objects.update_or_create(
                    slug=c["slug"],
                    defaults={"name": c["name"], "sort_order": c["sort_order"]},
                )
                cat_map[c["slug"]] = cat

            # Products
            count = 0
            for cat_slug, name, price, is_veg, desc, img_slug in RAAT_BHARI_PRODUCTS:
                product, _ = Product.objects.update_or_create(
                    brand=brand,
                    slug=img_slug,
                    defaults={
                        "category": cat_map[cat_slug],
                        "name": name,
                        "description": desc,
                        "price": price,
                        "is_veg": is_veg,
                        "is_available": True,
                        "image_url": f"/static/img/products/{img_slug}.jpg",
                        "prep_minutes": 15,
                    },
                )
                count += 1
            self.stdout.write(f"Seeded {count} products across {len(cat_map)} categories.")

            # Specials — stored as products under a "special" category
            special_cat, _ = Category.objects.update_or_create(
                slug="raat-bhari-special",
                defaults={"name": "Raat Bhari Special", "sort_order": 99},
            )
            special_count = 0
            for name, price, is_veg, desc, img_slug in RAAT_BHARI_SPECIAL:
                product, _ = Product.objects.update_or_create(
                    brand=brand,
                    slug=img_slug,
                    defaults={
                        "category": special_cat,
                        "name": name,
                        "description": desc,
                        "price": price,
                        "is_veg": is_veg,
                        "is_available": True,
                        "is_featured": True,
                        "image_url": f"/static/img/products/{img_slug}.jpg",
                        "prep_minutes": 25,
                    },
                )
                special_count += 1
            self.stdout.write(f"Seeded {special_count} special items.")

        self.stdout.write(self.style.SUCCESS("Raat Bhari Kitchen seeded successfully."))
