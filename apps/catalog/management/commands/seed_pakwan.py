"""Seed the PAKWAN platform with realistic Nepali demo data.

    python manage.py seed_pakwan

Idempotent: every record is get_or_create'd (products are refreshed to the
canonical price/description on re-run). Run after `migrate`.

Users created (password comes from the PAKWAN_SEED_PASSWORD env var, default
"Pakwan@123" — change it before any real deployment):

    superadmin / admin@pakwan.com.np   Super Administrator (+ Django admin)
    admin      / manager@pakwan.com.np Administrator (+ Django admin)
    kitchen1-3 (chef accounts)         Kitchen Staff
    rita, bipin, anjali, sushant       Customers
"""
import os
from datetime import time as dt_time
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Brand, Category, Option, OptionGroup, Product
from apps.inventory.models import Ingredient, RecipeLine, StockMovement
from apps.orders.models import DeliverySlot, Order, Payment, Promotion
from apps.orders.services import OrderService


# Seed imagery lives in static/img/seed/ (downloaded from Unsplash/Pexels once,
# so pages never depend on those CDNs at runtime). File names map 1:1 to the
# source photo ids:
#   unsplash: https://images.unsplash.com/photo-{pid}?auto=format&fit=crop&w=720&q=70
#   pexels:   https://images.pexels.com/photos/{pid}/pexels-photo-{pid}.jpeg?auto=compress&cs=tinysrgb&w=720


def unsplash(pid: str) -> str:
    return f"/static/img/seed/u{pid.split('-')[0]}.jpg"


def pexels(pid: str) -> str:
    return f"/static/img/seed/p{pid}.jpg"


BRANDS = [
    {
        "slug": "momo-junction", "name": "Momo Junction", "sort_order": 1,
        "tagline": "Hand-pleated dumplings, three ways",
        "description": "Steamed, fried and jhol — Nepal's favourite snack made fresh through the day.",
        "image_url": unsplash("1496116218417-1a781b1c416c"), "accent_color": "#D93636",
    },
    {
        "slug": "thakali-ghar", "name": "Thakali Ghar", "sort_order": 2,
        "tagline": "The classic Nepali thali, done right",
        "description": "Dal, bhat, tarkari and achar served ghar-jasto — homestyle comfort from Mustang.",
        "image_url": unsplash("1585937421612-70a008356fbe"), "accent_color": "#C77B2E",
    },
    {
        "slug": "burger-lab", "name": "Burger Lab", "sort_order": 3,
        "tagline": "Smashed patties, toasted buns",
        "description": "Juicy chicken patties, melting cheese and house sauces stacked high.",
        "image_url": unsplash("1568901346375-23c9450c58cd"), "accent_color": "#2B2B2B",
    },
    {
        "slug": "chowmein-express", "name": "Chowmein Express", "sort_order": 4,
        "tagline": "Wok-tossed noodles in minutes",
        "description": "Street-style chowmein with crackling vegetables and signature sauces.",
        "image_url": unsplash("1585032226651-759b368d7246"), "accent_color": "#2E8C7A",
    },
    {
        "slug": "sweet-treats", "name": "Sweet Treats", "sort_order": 5,
        "tagline": "Brownies, cheesecake & shakes",
        "description": "Dessert lab: fudgy brownies, creamy cheesecake and thick milkshakes.",
        "image_url": unsplash("1563805042-7684c019e1cb"), "accent_color": "#C2447F",
    },
]

CATEGORIES = [
    ("dumplings", "Dumplings", 1),
    ("thali-set", "Thali Set", 2),
    ("burgers", "Burgers", 3),
    ("noodles", "Noodles", 4),
    ("desserts", "Desserts", 5),
    ("beverages", "Beverages", 6),
]

PRODUCTS = [
    {
        "brand": "momo-junction", "category": "dumplings", "slug": "chicken-momo",
        "name": "Chicken Momo", "price": Decimal("180.00"), "prep_minutes": 15,
        "is_veg": False, "is_featured": True,
        "image_url": unsplash("1496116218417-1a781b1c416c"),
        "description": "Ten juicy chicken dumplings, hand-pleated and steamed to order. Served with our roasted-tomato achar.",
    },
    {
        "brand": "momo-junction", "category": "dumplings", "slug": "veg-momo",
        "name": "Veg Momo", "price": Decimal("130.00"), "prep_minutes": 15,
        "is_veg": True, "is_featured": False,
        "image_url": unsplash("1563245372-f21724e3856d"),
        "description": "Cabbage, carrot and spring onion dumplings — light, steamed and endlessly snackable.",
    },
    {
        "brand": "momo-junction", "category": "dumplings", "slug": "jhol-momo",
        "name": "Jhol Momo", "price": Decimal("200.00"), "prep_minutes": 20,
        "is_veg": False, "is_featured": True,
        "image_url": unsplash("1534422298391-e4f8c172dddb"),
        "description": "Open-sealed chicken momo drowned in spicy jhol achar broth. A Kathmandu institution in a bowl.",
    },
    {
        "brand": "thakali-ghar", "category": "thali-set", "slug": "chicken-thali",
        "name": "Chicken Thali", "price": Decimal("350.00"), "prep_minutes": 25,
        "is_veg": False, "is_featured": True,
        "image_url": unsplash("1585937421612-70a008356fbe"),
        "description": "Bhat, dal, chicken curry, seasonal tarkari, saag, achar and ghee — the full Thakali spread.",
    },
    {
        "brand": "thakali-ghar", "category": "thali-set", "slug": "veg-thali",
        "name": "Veg Thali", "price": Decimal("250.00"), "prep_minutes": 20,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("32797056"),
        "description": "Vegetarian thali with dal, rice, two seasonal tarkari, saag and homemade achar.",
    },
    {
        "brand": "burger-lab", "category": "burgers", "slug": "chicken-burger",
        "name": "Chicken Burger", "price": Decimal("250.00"), "prep_minutes": 12,
        "is_veg": False, "is_featured": True,
        "image_url": unsplash("1568901346375-23c9450c58cd"),
        "description": "Crispy-smashed chicken patty, lettuce, house mayo and ketchup on a buttered bun. Fries on the side.",
    },
    {
        "brand": "burger-lab", "category": "burgers", "slug": "cheese-burger",
        "name": "Cheese Burger", "price": Decimal("280.00"), "prep_minutes": 12,
        "is_veg": False, "is_featured": False,
        "image_url": pexels("19247567"),
        "description": "Double cheese slices over a juicy chicken patty with crisp lettuce and lab sauce. Fries included.",
    },
    {
        "brand": "chowmein-express", "category": "noodles", "slug": "chicken-chowmein",
        "name": "Chicken Chowmein", "price": Decimal("180.00"), "prep_minutes": 15,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1585032226651-759b368d7246"),
        "description": "Wok-tossed noodles with shredded chicken, spring onion and our street-style sauce.",
    },
    {
        "brand": "chowmein-express", "category": "noodles", "slug": "veg-chowmein",
        "name": "Veg Chowmein", "price": Decimal("140.00"), "prep_minutes": 15,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("29145755"),
        "description": "Crunchy vegetables tossed with noodles in soy and chilli — quick, light, satisfying.",
    },
    {
        "brand": "sweet-treats", "category": "desserts", "slug": "chocolate-brownie",
        "name": "Chocolate Brownie", "price": Decimal("150.00"), "prep_minutes": 5,
        "is_veg": True, "is_featured": True,
        "image_url": pexels("27359378"),
        "description": "Dense, fudgy dark-chocolate brownie, warmed and served with optional ice cream.",
    },
    {
        "brand": "sweet-treats", "category": "desserts", "slug": "new-york-cheesecake",
        "name": "New York Cheesecake", "price": Decimal("220.00"), "prep_minutes": 5,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("32083393"),
        "description": "Baked cream-cheese slice on a buttery biscuit base, finished with strawberry topping.",
    },
    {
        "brand": "sweet-treats", "category": "beverages", "slug": "oreo-milkshake",
        "name": "Oreo Milkshake", "price": Decimal("180.00"), "prep_minutes": 6,
        "is_veg": True, "is_featured": False,
        "image_url": unsplash("1572490122747-3968b75cc699"),
        "description": "Cookies-and-cream shake blended thick with vanilla ice cream and crowned with whipped cream.",
    },
    {
        "brand": "momo-junction", "category": "dumplings", "slug": "kothey-momo",
        "name": "Kothey Momo", "price": Decimal("160.00"), "prep_minutes": 18,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1563245372-f21724e3856d"),
        "description": "Pan-fried chicken dumplings with a crisp bottom and juicy filling, served with sesame achar.",
    },
    {
        "brand": "momo-junction", "category": "dumplings", "slug": "buff-momo",
        "name": "Buff Momo", "price": Decimal("190.00"), "prep_minutes": 15,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1496116218417-1a781b1c416c"),
        "description": "Traditional Newari-style buffalo meat momo, spiced with timur and sesame — rich and earthy.",
    },
    {
        "brand": "thakali-ghar", "category": "thali-set", "slug": "pork-thali",
        "name": "Pork Thali", "price": Decimal("380.00"), "prep_minutes": 30,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1585937421612-70a008356fbe"),
        "description": "Bhat, dal, pork curry, seasonal tarkari, saag, achar and ghee — a hearty Thakali platter.",
    },
    {
        "brand": "thakali-ghar", "category": "thali-set", "slug": "dal-bhat",
        "name": "Dal Bhat", "price": Decimal("220.00"), "prep_minutes": 18,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("32797056"),
        "description": "Simple, comforting dal-bhat with rice, lentils, seasonal tarkari, saag and homemade achar.",
    },
    {
        "brand": "burger-lab", "category": "burgers", "slug": "veg-burger",
        "name": "Veg Burger", "price": Decimal("220.00"), "prep_minutes": 12,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("19247567"),
        "description": "Crisp vegetable patty with lettuce, tomato and house mayo on a toasted bun. Fries on the side.",
    },
    {
        "brand": "burger-lab", "category": "burgers", "slug": "double-chicken-burger",
        "name": "Double Chicken Burger", "price": Decimal("320.00"), "prep_minutes": 14,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1568901346375-23c9450c58cd"),
        "description": "Two smashed chicken patties, double cheese, lettuce and lab sauce — for serious appetites.",
    },
    {
        "brand": "chowmein-express", "category": "noodles", "slug": "egg-chowmein",
        "name": "Egg Chowmein", "price": Decimal("160.00"), "prep_minutes": 15,
        "is_veg": False, "is_featured": False,
        "image_url": unsplash("1585032226651-759b368d7246"),
        "description": "Wok-tossed noodles with scrambled egg, spring onion and street-style sauce.",
    },
    {
        "brand": "chowmein-express", "category": "noodles", "slug": "hakka-noodles",
        "name": "Hakka Noodles", "price": Decimal("150.00"), "prep_minutes": 14,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("29145755"),
        "description": "Indo-Chinese style noodles tossed with crunchy vegetables in soy, vinegar and chilli.",
    },
    {
        "brand": "sweet-treats", "category": "beverages", "slug": "mango-lassi",
        "name": "Mango Lassi", "price": Decimal("140.00"), "prep_minutes": 5,
        "is_veg": True, "is_featured": False,
        "image_url": unsplash("1563805042-7684c019e1cb"),
        "description": "Thick, chilled mango-yoghurt drink — sweet, tangy and refreshing after a spicy meal.",
    },
    {
        "brand": "sweet-treats", "category": "desserts", "slug": "gulab-jamun",
        "name": "Gulab Jamun", "price": Decimal("120.00"), "prep_minutes": 5,
        "is_veg": True, "is_featured": False,
        "image_url": pexels("27359378"),
        "description": "Soft milk-solid dumplings soaked in warm rose-cardamom syrup. Two pieces per serve.",
    },
]

OPTION_GROUPS = [
    {
        "name": "Spice Level", "is_required": True, "min_select": 0, "max_select": 1,
        "options": [("Mild", "0.00", True), ("Medium", "0.00", False), ("Extra Hot", "30.00", False)],
        "products": ["chicken-momo", "veg-momo", "jhol-momo", "chicken-thali", "veg-thali", "chicken-chowmein", "veg-chowmein"],
    },
    {
        "name": "Make It A Combo", "is_required": False, "min_select": 0, "max_select": 1,
        "options": [("No Thanks", "0.00", True), ("Fries + Soft Drink", "120.00", False), ("Double the Portion", "150.00", False)],
        "products": ["chicken-momo", "veg-momo", "jhol-momo", "chicken-burger", "cheese-burger", "chicken-chowmein", "veg-chowmein"],
    },
    {
        "name": "Add-Ons", "is_required": False, "min_select": 0, "max_select": 3,
        "options": [("Extra Achar", "20.00", False), ("Boiled Egg", "30.00", False), ("Cheese Slice", "40.00", False), ("Extra Chutney", "20.00", False)],
        "products": ["chicken-momo", "veg-momo", "jhol-momo", "chicken-burger", "cheese-burger", "chicken-chowmein", "veg-chowmein"],
    },
    {
        "name": "Extra Cheese", "is_required": False, "min_select": 0, "max_select": 1,
        "options": [("Regular Cheese", "0.00", True), ("Double Cheese", "50.00", False)],
        "products": ["chicken-burger", "cheese-burger", "chicken-chowmein", "veg-chowmein"],
    },
    {
        "name": "Toppings", "is_required": False, "min_select": 0, "max_select": 3,
        "options": [("Vanilla Ice Cream Scoop", "60.00", False), ("Chocolate Sauce", "30.00", False), ("Roasted Nuts", "40.00", False)],
        "products": ["chocolate-brownie", "new-york-cheesecake", "oreo-milkshake"],
    },
    {
        "name": "Shake Size", "is_required": True, "min_select": 0, "max_select": 1,
        "options": [("Regular", "0.00", True), ("Large", "40.00", False)],
        "products": ["oreo-milkshake"],
    },
]

INGREDIENTS = [
    # name, unit, stock, reorder, cost per unit
    ("Wheat Flour", "kg", "60", "10", "95"),
    ("Chicken", "kg", "45", "8", "380"),
    ("Cabbage", "kg", "25", "5", "60"),
    ("Carrot", "kg", "20", "4", "70"),
    ("Onion", "kg", "30", "6", "55"),
    ("Garlic", "kg", "8", "1.5", "250"),
    ("Ginger", "kg", "8", "1.5", "180"),
    ("Fresh Coriander", "kg", "6", "1", "80"),
    ("Spring Onion", "kg", "10", "2", "60"),
    ("Soy Sauce", "l", "12", "2", "320"),
    ("Chilli Sauce", "l", "10", "2", "280"),
    ("Momo Spice Mix", "kg", "6", "1", "450"),
    ("Cooking Oil", "l", "25", "5", "280"),
    ("Basmati Rice", "kg", "80", "15", "140"),
    ("Red Lentils (Musuro Dal)", "kg", "30", "6", "180"),
    ("Ghee", "l", "6", "1", "900"),
    ("Cumin Powder", "kg", "4", "0.8", "600"),
    ("Turmeric Powder", "kg", "3", "0.6", "350"),
    ("Salt", "kg", "20", "3", "30"),
    ("Tomatoes", "kg", "35", "6", "80"),
    ("Spinach", "kg", "12", "2", "60"),
    ("Potatoes", "kg", "50", "8", "60"),
    ("Green Beans", "kg", "10", "2", "120"),
    ("Cauliflower", "kg", "15", "3", "90"),
    ("Lemon", "pc", "60", "10", "15"),
    ("Burger Bun", "pc", "80", "15", "25"),
    ("Chicken Patty", "pc", "70", "12", "95"),
    ("Cheese Slice", "pc", "90", "15", "35"),
    ("Lettuce", "kg", "8", "1.5", "160"),
    ("Mayonnaise", "l", "8", "1.5", "420"),
    ("Tomato Ketchup", "l", "10", "2", "260"),
    ("Egg Noodles", "kg", "30", "5", "180"),
    ("Mixed Vegetables (Frozen)", "kg", "20", "4", "150"),
    ("Dark Chocolate", "kg", "10", "2", "850"),
    ("Unsalted Butter", "kg", "8", "1.5", "780"),
    ("Cocoa Powder", "kg", "5", "1", "650"),
    ("Sugar", "kg", "25", "5", "120"),
    ("Eggs", "pc", "120", "20", "18"),
    ("Cream Cheese", "kg", "9", "2", "950"),
    ("Digestive Biscuits", "kg", "8", "1.5", "260"),
    ("Strawberry Topping", "l", "6", "1", "380"),
    ("Oreo Biscuits", "pc", "90", "15", "20"),
    ("Fresh Milk", "l", "40", "8", "120"),
    ("Vanilla Ice Cream", "l", "12", "2", "550"),
    ("Whipped Cream", "l", "8", "1.5", "480"),
]

RECIPES = {
    "chicken-momo": [
        ("Wheat Flour", "0.08"), ("Chicken", "0.12"), ("Onion", "0.02"),
        ("Garlic", "0.005"), ("Ginger", "0.005"), ("Fresh Coriander", "0.01"),
        ("Momo Spice Mix", "0.008"), ("Cooking Oil", "0.008"), ("Soy Sauce", "0.01"),
    ],
    "veg-momo": [
        ("Wheat Flour", "0.08"), ("Cabbage", "0.06"), ("Carrot", "0.04"),
        ("Onion", "0.02"), ("Garlic", "0.005"), ("Ginger", "0.005"),
        ("Fresh Coriander", "0.01"), ("Momo Spice Mix", "0.008"), ("Cooking Oil", "0.008"),
    ],
    "jhol-momo": [
        ("Wheat Flour", "0.08"), ("Chicken", "0.12"), ("Onion", "0.02"),
        ("Garlic", "0.005"), ("Ginger", "0.005"), ("Fresh Coriander", "0.01"),
        ("Momo Spice Mix", "0.008"), ("Cooking Oil", "0.008"), ("Soy Sauce", "0.01"),
        ("Tomatoes", "0.06"), ("Chilli Sauce", "0.02"), ("Cumin Powder", "0.003"),
    ],
    "chicken-thali": [
        ("Basmati Rice", "0.35"), ("Chicken", "0.25"), ("Red Lentils (Musuro Dal)", "0.12"),
        ("Tomatoes", "0.08"), ("Onion", "0.04"), ("Ghee", "0.01"),
        ("Cumin Powder", "0.005"), ("Turmeric Powder", "0.004"), ("Salt", "0.004"),
        ("Cauliflower", "0.08"), ("Spinach", "0.05"), ("Potatoes", "0.10"), ("Lemon", "1"),
    ],
    "veg-thali": [
        ("Basmati Rice", "0.35"), ("Red Lentils (Musuro Dal)", "0.12"), ("Potatoes", "0.12"),
        ("Cauliflower", "0.08"), ("Spinach", "0.06"), ("Green Beans", "0.05"),
        ("Tomatoes", "0.08"), ("Onion", "0.04"), ("Ghee", "0.01"),
        ("Turmeric Powder", "0.004"), ("Cumin Powder", "0.005"), ("Salt", "0.004"), ("Lemon", "1"),
    ],
    "chicken-burger": [
        ("Burger Bun", "1"), ("Chicken Patty", "1"), ("Lettuce", "0.03"),
        ("Mayonnaise", "0.02"), ("Tomato Ketchup", "0.015"), ("Onion", "0.02"),
        ("Cooking Oil", "0.01"), ("Potatoes", "0.12"),
    ],
    "cheese-burger": [
        ("Burger Bun", "1"), ("Chicken Patty", "1"), ("Cheese Slice", "2"),
        ("Lettuce", "0.03"), ("Mayonnaise", "0.02"), ("Tomato Ketchup", "0.015"),
        ("Onion", "0.02"), ("Cooking Oil", "0.01"), ("Potatoes", "0.12"),
    ],
    "chicken-chowmein": [
        ("Egg Noodles", "0.2"), ("Chicken", "0.15"), ("Mixed Vegetables (Frozen)", "0.08"),
        ("Spring Onion", "0.02"), ("Soy Sauce", "0.02"), ("Chilli Sauce", "0.01"),
        ("Cooking Oil", "0.015"), ("Garlic", "0.005"),
    ],
    "veg-chowmein": [
        ("Egg Noodles", "0.2"), ("Mixed Vegetables (Frozen)", "0.12"), ("Cabbage", "0.05"),
        ("Spring Onion", "0.02"), ("Soy Sauce", "0.02"), ("Chilli Sauce", "0.01"),
        ("Cooking Oil", "0.015"), ("Garlic", "0.005"),
    ],
    "chocolate-brownie": [
        ("Dark Chocolate", "0.06"), ("Unsalted Butter", "0.05"), ("Wheat Flour", "0.05"),
        ("Sugar", "0.08"), ("Eggs", "1"), ("Cocoa Powder", "0.02"),
    ],
    "new-york-cheesecake": [
        ("Cream Cheese", "0.12"), ("Digestive Biscuits", "0.05"), ("Unsalted Butter", "0.03"),
        ("Sugar", "0.06"), ("Eggs", "1"), ("Strawberry Topping", "0.03"),
    ],
    "oreo-milkshake": [
        ("Fresh Milk", "0.3"), ("Oreo Biscuits", "2"), ("Vanilla Ice Cream", "0.1"),
        ("Sugar", "0.015"), ("Whipped Cream", "0.02"),
    ],
}

PROMOTIONS = [
    {
        "code": "WELCOME10", "name": "10% off your order",
        "description": "10% discount, capped at Rs. 200. No minimum.",
        "discount_type": "percent", "discount_value": "10", "min_subtotal": "0",
        "max_discount": "200", "free_delivery": False,
    },
    {
        "code": "MOMO50", "name": "Rs. 50 off momo feasts",
        "description": "Flat Rs. 50 off on subtotals of Rs. 300 or more.",
        "discount_type": "fixed", "discount_value": "50", "min_subtotal": "300",
        "max_discount": "", "free_delivery": False,
    },
    {
        "code": "FREEDL", "name": "Free delivery",
        "description": "Free delivery on subtotals of Rs. 500 or more.",
        "discount_type": "fixed", "discount_value": "0", "min_subtotal": "500",
        "max_discount": "", "free_delivery": True,
    },
    {
        "code": "DASHIAN15", "name": "15% off big orders",
        "description": "15% off (max Rs. 500) on subtotals of Rs. 1000 or more.",
        "discount_type": "percent", "discount_value": "15", "min_subtotal": "1000",
        "max_discount": "500", "free_delivery": False,
    },
]

USERS = [
    # username, email, first, last, role, phone, address, flags
    ("superadmin", "superadmin@pakwan.com.np", "Dipesh", "Shrestha", "superadmin", "9851000001", "Pakwan Central Kitchen, Balaju, Kathmandu", "super"),
    ("admin", "manager@pakwan.com.np", "Sunita", "Karki", "admin", "9851000002", "Pakwan Central Kitchen, Balaju, Kathmandu", "staff"),
    ("kitchen1", "kitchen1@pakwan.com.np", "Bikash", "Tamang", "kitchen", "9851000003", "", ""),
    ("kitchen2", "kitchen2@pakwan.com.np", "Anisha", "Rai", "kitchen", "9851000004", "", ""),
    ("kitchen3", "kitchen3@pakwan.com.np", "Prakash", "Magar", "kitchen", "9851000005", "", ""),
    ("rider1", "rider1@pakwan.com.np", "Hari", "Bahadur", "rider", "9851000006", "", ""),
    ("rider2", "rider2@pakwan.com.np", "Ganesh", "Thapa", "rider", "9851000007", "", ""),
    ("rita", "rita.shrestha@example.com", "Rita", "Shrestha", "customer", "9841000001", "Kalanki-14, Kathmandu", ""),
    ("bipin", "bipin.adhikari@example.com", "Bipin", "Adhikari", "customer", "9812000002", "Baneshwor-10, Kathmandu", ""),
    ("anjali", "anjali.gurung@example.com", "Anjali", "Gurung", "customer", "9861000003", "Lazimpat-2, Kathmandu", ""),
    ("sushant", "sushant.thapa@example.com", "Sushant", "Thapa", "customer", "9808000004", "Chabahil-7, Kathmandu", ""),
]

SLOT_WINDOWS = [(dt_time(11, 0), dt_time(12, 0)), (dt_time(12, 0), dt_time(14, 0)),
                (dt_time(14, 0), dt_time(16, 0)), (dt_time(18, 0), dt_time(20, 0))]


class Command(BaseCommand):
    help = "Seed PAKWAN demo data: users, brands, menu, options, inventory, slots, promos, sample orders."

    def handle(self, *args, **options):
        password = os.environ.get("PAKWAN_SEED_PASSWORD", "Pakwan@123")
        self._seed_users(password)
        self._seed_brands_and_categories()
        products = self._seed_products()
        self._seed_options(products)
        self._seed_inventory()
        self._seed_slots()
        self._seed_promotions()
        self._seed_sample_orders()
        self._seed_reviews(products)
        self.stdout.write(self.style.SUCCESS("Seed complete."))
        self.stdout.write("  Logins use the PAKWAN_SEED_PASSWORD (default 'Pakwan@123').")

    # ------------------------------------------------------------------
    def _seed_users(self, password):
        for username, email, first, last, role, phone, address, flags in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email, "first_name": first, "last_name": last,
                    "role": role, "phone": phone, "address": address,
                    "is_staff": flags in ("super", "staff"),
                    "is_superuser": flags == "super",
                },
            )
            if created:
                user.set_password(password)
                user.save()
            elif user.email != email or user.role != role:
                user.email, user.role, user.phone, user.address = email, role, phone, address
                user.save(update_fields=["email", "role", "phone", "address"])
        self.stdout.write(f"Users ready ({len(USERS)} accounts).")

    def _seed_brands_and_categories(self):
        for payload in BRANDS:
            brand, _ = Brand.objects.get_or_create(
                slug=payload["slug"], defaults={**payload, "is_active": True}
            )
            changed = []
            for field in ("name", "tagline", "description", "image_url", "accent_color", "sort_order"):
                if getattr(brand, field) != payload[field]:
                    setattr(brand, field, payload[field])
                    changed.append(field)
            if changed:
                brand.save(update_fields=changed)
        for slug, name, order in CATEGORIES:
            Category.objects.get_or_create(slug=slug, defaults={"name": name, "sort_order": order})
        self.stdout.write(f"Brands ({Brand.objects.count()}) and categories ({Category.objects.count()}) ready.")

    def _seed_products(self):
        brands = {b.slug: b for b in Brand.objects.all()}
        categories = {c.slug: c for c in Category.objects.all()}
        products = {}
        for payload in PRODUCTS:
            brand, category = brands[payload["brand"]], categories[payload["category"]]
            product, created = Product.objects.get_or_create(
                brand=brand, slug=payload["slug"],
                defaults={
                    "category": category,
                    "name": payload["name"],
                    "description": payload["description"],
                    "price": payload["price"],
                    "image_url": payload["image_url"],
                    "prep_minutes": payload["prep_minutes"],
                    "is_veg": payload["is_veg"],
                    "is_featured": payload["is_featured"],
                    "is_available": True,
                },
            )
            if not created:
                # keep the canonical price/details accurate on re-runs
                product.category = category
                product.name = payload["name"]
                product.description = payload["description"]
                product.price = payload["price"]
                product.image_url = payload["image_url"]
                product.prep_minutes = payload["prep_minutes"]
                product.is_veg = payload["is_veg"]
                product.is_featured = payload["is_featured"]
                product.save()
            products[payload["slug"]] = product
        self.stdout.write(f"Products ready ({len(products)} dishes at canonical prices).")
        return products

    def _seed_options(self, products):
        by_slug = {p.slug: p for p in products.values()}
        for spec in OPTION_GROUPS:
            group, _ = OptionGroup.objects.get_or_create(
                name=spec["name"],
                defaults={
                    "is_required": spec["is_required"],
                    "min_select": spec["min_select"],
                    "max_select": spec["max_select"],
                },
            )
            for name, delta, is_default in spec["options"]:
                Option.objects.get_or_create(
                    group=group, name=name,
                    defaults={"price_delta": Decimal(delta), "is_default": is_default},
                )
            for slug in spec["products"]:
                if slug in by_slug:
                    by_slug[slug].option_groups.add(group)
        self.stdout.write(f"Option groups ready ({OptionGroup.objects.count()}).")

    def _seed_inventory(self):
        for name, unit, stock, reorder, cost in INGREDIENTS:
            ingredient, created = Ingredient.objects.get_or_create(
                name=name,
                defaults={
                    "unit": unit, "current_stock": Decimal(stock),
                    "reorder_level": Decimal(reorder), "cost_per_unit": Decimal(cost),
                },
            )
            if created and not ingredient.movements.exists():
                StockMovement.objects.create(
                    ingredient=ingredient, delta=Decimal(stock),
                    reason=StockMovement.Reasons.INITIAL, reference="seed opening stock",
                )
        for slug, lines in RECIPES.items():
            product = Product.objects.filter(slug=slug).first()
            if not product:
                continue
            for ingredient_name, qty in lines:
                ingredient = Ingredient.objects.filter(name=ingredient_name).first()
                if ingredient:
                    RecipeLine.objects.get_or_create(
                        product=product, ingredient=ingredient,
                        defaults={"qty_per_serving": Decimal(qty)},
                    )
        self.stdout.write(f"Inventory ready ({Ingredient.objects.count()} ingredients, {RecipeLine.objects.count()} recipe lines).")

    def _seed_slots(self):
        today = timezone.localdate()
        created = 0
        for offset in range(7):
            date = today + timezone.timedelta(days=offset)
            for start, end in SLOT_WINDOWS:
                _, was_created = DeliverySlot.objects.get_or_create(
                    date=date, start_time=start,
                    defaults={"end_time": end, "capacity": 20, "is_active": True},
                )
                created += was_created
        self.stdout.write(f"Delivery slots ready ({created} new, {DeliverySlot.objects.count()} total).")

    def _seed_promotions(self):
        today = timezone.localdate()
        horizon = today + timezone.timedelta(days=30)
        for spec in PROMOTIONS:
            promo, _ = Promotion.objects.get_or_create(
                code=spec["code"],
                defaults={
                    "name": spec["name"], "description": spec["description"],
                    "discount_type": spec["discount_type"],
                    "discount_value": Decimal(spec["discount_value"]),
                    "min_subtotal": Decimal(spec["min_subtotal"]),
                    "max_discount": Decimal(spec["max_discount"]) if spec["max_discount"] else None,
                    "free_delivery": spec["free_delivery"],
                    "valid_from": today, "valid_to": horizon, "is_active": True,
                },
            )
        self.stdout.write(f"Promotions ready ({Promotion.objects.count()} codes).")

    # ------------------------------------------------------------------
    def _seed_sample_orders(self):
        if Order.objects.exists():
            self.stdout.write("Sample orders skipped (orders already exist).")
            return

        kitchen = User.objects.filter(username="kitchen1").first()
        users = {u.username: u for u in User.objects.filter(role=User.Roles.CUSTOMER)}
        products = {p.slug: p for p in Product.objects.all()}

        def options_for(names):
            return list(Option.objects.filter(name__in=names))

        tomorrow_slot = DeliverySlot.objects.filter(
            date=timezone.localdate() + timezone.timedelta(days=1), start_time=dt_time(11, 0)
        ).first()

        def make_order(user, lines, *, statuses, slot=None, priority="normal", assigned=None):
            """lines: [(product, [option names], qty)]"""
            order = Order.objects.create(
                number=OrderService.generate_number(),
                user=user,
                status=Order.Status.NEW,
                priority=priority,
                order_type=Order.OrderType.DELIVERY,
                customer_name=(user.get_full_name() or user.username).title(),
                phone=user.phone or "9841000001",
                delivery_address=user.address or "Kathmandu",
                notes="",
                slot=slot,
                assigned_to=assigned,
            )
            subtotal = Decimal("0")
            for product, option_names, qty in lines:
                options = options_for(option_names)
                unit = product.price + sum(o.price_delta for o in options)
                subtotal += unit * qty
                order.items.create(
                    product=product,
                    product_name=product.name,
                    brand_name=product.brand.name,
                    unit_price=unit,
                    quantity=qty,
                    options_text=", ".join(o.name for o in options),
                    line_total=unit * qty,
                )
            delivery_fee = Decimal("0") if subtotal >= Decimal(str(settings.FREE_DELIVERY_ABOVE)) else Decimal(str(settings.DELIVERY_FEE))
            order.subtotal = subtotal
            order.delivery_fee = delivery_fee
            order.total = subtotal + delivery_fee
            order.save()
            Payment.objects.create(order=order, method=Payment.Method.COD, amount=order.total)
            for status_value in statuses:
                try:
                    OrderService.transition(order, status_value, actor=kitchen)
                except Exception as exc:  # degrade gracefully, never fail the seed
                    self.stdout.write(self.style.WARNING(f"  sample order {order.number}: {exc}"))
                    break
            return order

        rita = users.get("rita")
        bipin = users.get("bipin")
        anjali = users.get("anjali")

        if rita:
            make_order(
                rita,
                [(products["chicken-momo"], ["Extra Hot"], 2), (products["chicken-thali"], ["Medium"], 1)],
                statuses=["accepted", "preparing", "ready", "dispatched", "delivered"],
                slot=tomorrow_slot,
            )
        if bipin:
            make_order(
                bipin,
                [(products["cheese-burger"], ["Medium"], 1), (products["oreo-milkshake"], ["Large"], 1)],
                statuses=["accepted", "preparing", "ready", "dispatched", "delivered"],
                slot=tomorrow_slot,
            )
        if anjali:
            make_order(
                anjali,
                [(products["jhol-momo"], ["Medium", "Extra Achar"], 1),
                 (products["chocolate-brownie"], ["Vanilla Ice Cream Scoop"], 1)],
                statuses=["accepted", "preparing"],
                slot=tomorrow_slot,
                priority="high",
                assigned=kitchen,
            )

        self.stdout.write(f"Sample orders ready ({Order.objects.count()} orders in DB).")

    def _seed_reviews(self, products):
        """Demo customer reviews — real DB rows the homepage testimonial strip reads."""
        from apps.catalog.models import Review

        demo = [
            ("rita", "chicken-momo", 5,
             "The momos arrived still steaming and the achar is the real deal — properly roasted "
             "tomatoes with a kick. This is my weekly order now."),
            ("bipin", "chicken-thali", 5,
             "Portion is generous and everything tasted home-cooked, especially the dal. "
             "Delivery landed inside my chosen window to the minute."),
            ("anjali", "jhol-momo", 4,
             "The jhol achar broth is addictive and the momos were juicy. One dumpling was "
             "slightly torn, but the flavour more than made up for it."),
            ("sushant", "chicken-chowmein", 4,
             "Good wok-hei for a delivery kitchen and the veg mix was fresh. I would like a "
             "bigger chili option next time."),
            ("rita", "chocolate-brownie", 5,
             "Warm brownie with the ice cream scoop — ordered twice in one week. Not sorry."),
            ("bipin", "veg-momo", 3,
             "Decent snack for the price, though I found the filling a touch mild. "
             "The dipping chutney rescued it."),
        ]
        created = 0
        for username, slug, rating, comment in demo:
            user = User.objects.filter(username=username).first()
            product = products.get(slug)
            if not user or not product:
                continue
            _, was_created = Review.objects.get_or_create(
                product=product, user=user,
                defaults={"rating": rating, "comment": comment},
            )
            created += 1 if was_created else 0
        self.stdout.write(f"Reviews ready ({Review.objects.count()} in DB, {created} new).")
