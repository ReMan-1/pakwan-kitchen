"""RAAT BHARI menu data — stored separately for easy price/name updates.
Edit this file to add, remove, or change menu items without touching code.
"""

RAAT_BHARI_BRAND = {
    "name": "Raat Bhari Kitchen",
    "slug": "raat-bhari-kitchen",
    "tagline": "Late Night Flavors — Premium Delivery",
    "description": "Late night cravings, premium delivery. Momos, chowmein, biryani and more, served fresh to your door.",
    "image_url": "/static/img/brands/raat-bhari-kitchen.jpg",
    "accent_color": "#1B5E20",
    "is_active": True,
    "sort_order": 6,
}

RAAT_BHARI_CATEGORIES = [
    {"name": "Momo Items", "slug": "momo-items", "sort_order": 1},
    {"name": "Chowmein & Noodles", "slug": "chowmein-noodles", "sort_order": 2},
    {"name": "Rice Items", "slug": "rice-items", "sort_order": 3},
    {"name": "Sadeko Items", "slug": "sadeko-items", "sort_order": 4},
    {"name": "Veg Snacks", "slug": "veg-snacks", "sort_order": 5},
    {"name": "Curry Items", "slug": "curry-items", "sort_order": 6},
    {"name": "Roti & Paratha Items", "slug": "roti-paratha-items", "sort_order": 7},
    {"name": "Non Veg Items", "slug": "non-veg-items", "sort_order": 8},
    {"name": "Egg Items", "slug": "egg-items", "sort_order": 9},
    {"name": "Pakoda Items", "slug": "pakoda-items", "sort_order": 10},
    {"name": "Burger & Rolls", "slug": "burger-rolls", "sort_order": 11},
    {"name": "Biryani Items", "slug": "biryani-items", "sort_order": 12},
]

# Each product: (category_slug, name, price, is_veg, description, image_slug)
RAAT_BHARI_PRODUCTS = [
    # MOMO ITEMS
    ("momo-items", "Veg Momo (Steam)", 120, True, "Steamed vegetable momos served with spicy achar.", "veg-momo-steam"),
    ("momo-items", "Veg Momo (Fry)", 150, True, "Fried vegetable momos served with spicy achar.", "veg-momo-fry"),
    ("momo-items", "Veg Momo (Kothe)", 180, True, "Pan-fried vegetable momos with crisp bottom.", "veg-momo-kothe"),
    ("momo-items", "Veg Momo (Chilli)", 200, True, "Chilli garlic vegetable momos tossed in sauces.", "veg-momo-chilli"),
    ("momo-items", "Veg Momo (Jhol)", 200, True, "Veg momos in spicy jhol achar broth.", "veg-momo-jhol"),
    ("momo-items", "Chicken Momo (Steam)", 150, False, "Steamed chicken momos served with spicy achar.", "chicken-momo-steam"),
    ("momo-items", "Chicken Momo (Fry)", 200, False, "Fried chicken momos served with spicy achar.", "chicken-momo-fry"),
    ("momo-items", "Chicken Momo (Kothe)", 220, False, "Pan-fried chicken momos with crisp bottom.", "chicken-momo-kothe"),
    ("momo-items", "Chicken Momo (Chilli)", 250, False, "Chilli garlic chicken momos tossed in sauces.", "chicken-momo-chilli"),
    ("momo-items", "Chicken Momo (Jhol)", 250, False, "Chicken momos in spicy jhol achar broth.", "chicken-momo-jhol"),
    # CHOWMEIN & NOODLES
    ("chowmein-noodles", "Veg Chowmein", 120, True, "Wok-tossed noodles with fresh vegetables and soy sauce.", "veg-chowmein"),
    ("chowmein-noodles", "Egg Chowmein", 150, False, "Wok-tossed noodles with scrambled egg and vegetables.", "egg-chowmein"),
    ("chowmein-noodles", "Chicken Chowmein", 180, False, "Wok-tossed noodles with shredded chicken.", "chicken-chowmein"),
    ("chowmein-noodles", "Mix Chowmein", 220, False, "Noodles with chicken, egg and vegetables.", "mix-chowmein"),
    ("chowmein-noodles", "Spicy Current Noodles", 120, True, "Spicy current-style noodles with vegetables.", "spicy-current-noodles"),
    ("chowmein-noodles", "Keema Noodles", 280, False, "Noodles with minced chicken keema.", "keema-noodles"),
    # RICE ITEMS
    ("rice-items", "Veg Fried Rice", 150, True, "Wok-fried rice with mixed vegetables.", "veg-fried-rice"),
    ("rice-items", "Egg Fried Rice", 180, False, "Wok-fried rice with scrambled egg.", "egg-fried-rice"),
    ("rice-items", "Chicken Fried Rice", 230, False, "Wok-fried rice with shredded chicken.", "chicken-fried-rice"),
    ("rice-items", "Mix Fried Rice", 280, False, "Fried rice with chicken, egg and vegetables.", "mix-fried-rice"),
    # SADEKO ITEMS
    ("sadeko-items", "Chatpate", 100, True, "Spicy puffed rice snack with tangy tamarind chutney.", "chatpate"),
    ("sadeko-items", "Wai Wai Sadeko", 120, True, "Spicy Wai Wai noodles with onions and spices.", "wai-wai-sadeko"),
    ("sadeko-items", "Vatmas Sadeko", 120, True, "Spicy black bean (vatmas) sadeko.", "vatmas-sadeko"),
    ("sadeko-items", "Peanut Sadeko", 150, True, "Spicy roasted peanuts with onions and chilli.", "peanut-sadeko"),
    ("sadeko-items", "Masala Papad", 180, True, "Crispy papad topped with spiced onion-tomato mix.", "masala-papad"),
    ("sadeko-items", "Chicken Sadeko", 250, False, "Spicy shredded chicken sadeko with onions and lime.", "chicken-sadeko"),
    # VEG SNACKS
    ("veg-snacks", "French Fries", 130, True, "Crispy golden french fries with seasoning.", "french-fries"),
    ("veg-snacks", "Jeera Aloo", 150, True, "Potatoes stir-fried with cumin and spices.", "jeera-aloo"),
    ("veg-snacks", "Mustang Aloo", 180, True, "Mustang-style spiced potatoes.", "mustang-aloo"),
    ("veg-snacks", "Potato Chilli", 200, True, "Potato cubes tossed in chilli-garlic sauce.", "potato-chilli"),
    ("veg-snacks", "Paneer Chilli", 250, True, "Paneer cubes in chilli-garlic sauce.", "paneer-chilli"),
    # CURRY ITEMS
    ("curry-items", "Chicken Curry", 250, False, "Traditional Nepali chicken curry with gravy.", "chicken-curry"),
    ("curry-items", "Paneer Curry", 350, True, "Paneer in rich onion-tomato curry.", "paneer-curry"),
    ("curry-items", "Butter Chicken", 400, False, "Creamy butter chicken with makhani gravy.", "butter-chicken"),
    # ROTI & PARATHA ITEMS
    ("roti-paratha-items", "Plain Roti", 30, True, "Whole wheat plain roti.", "plain-roti"),
    ("roti-paratha-items", "Lacha Paratha", 50, True, "Flaky layered lacha paratha.", "lacha-paratha"),
    ("roti-paratha-items", "Plain Paratha", 100, True, "Whole wheat plain paratha.", "plain-paratha"),
    ("roti-paratha-items", "Aalu Paratha", 150, True, "Potato-stuffed whole wheat paratha.", "aalu-paratha"),
    # NON VEG ITEMS
    ("non-veg-items", "Sausage Fry", 250, False, "Crispy fried sausages with spices.", "sausage-fry"),
    ("non-veg-items", "Sausage Chilli", 300, False, "Sausages tossed in chilli-garlic sauce.", "sausage-chilli"),
    ("non-veg-items", "Chicken Chatpate", 250, False, "Spicy shredded chicken chatpate.", "chicken-chatpate"),
    ("non-veg-items", "Chicken Roast", 300, False, "Roasted chicken with Nepali spices.", "chicken-roast"),
    ("non-veg-items", "Chicken Nuggets", 330, False, "Crispy chicken nuggets with dip.", "chicken-nuggets"),
    ("non-veg-items", "Chicken Chilli", 320, False, "Chicken pieces in chilli sauce.", "chicken-chilli"),
    ("non-veg-items", "Chicken Lollipop", 350, False, "Chicken lollipops with spicy glaze.", "chicken-lollipop"),
    ("non-veg-items", "Chicken Popcorn", 300, False, "Bite-sized crispy chicken popcorn.", "chicken-popcorn"),
    ("non-veg-items", "Chicken Kurkure", 280, False, "Crispy kurkure-coated chicken.", "chicken-kurkure"),
    ("non-veg-items", "Wings Fry", 320, False, "Fried chicken wings with seasoning.", "wings-fry"),
    ("non-veg-items", "Hot Wings", 350, False, "Spicy hot chicken wings.", "hot-wings"),
    ("non-veg-items", "C. Fried Leg Piece", 400, False, "Crispy fried chicken leg piece.", "fried-leg-piece"),
    ("non-veg-items", "Nepali KFC Chicken", 400, False, "Nepali-style crispy fried chicken.", "nepali-kfc-chicken"),
    # EGG ITEMS
    ("egg-items", "Boiled Egg (2Pcs)", 100, False, "Two boiled eggs with salt and pepper.", "boiled-egg"),
    ("egg-items", "Fry Boiled Egg (2Pcs)", 150, False, "Fried boiled eggs with spices.", "fry-boiled-egg"),
    ("egg-items", "Plain Omelete", 100, False, "Plain egg omelete.", "plain-omelete"),
    ("egg-items", "Masala Omelete", 150, False, "Masala egg omelete with onions and chillies.", "masala-omelete"),
    ("egg-items", "Anda Chiura", 150, False, "Egg with beaten rice (chiura).", "anda-chiura"),
    ("egg-items", "Sunny Side Up Egg", 160, False, "Fried egg sunny side up.", "sunny-side-up"),
    # PAKODA ITEMS
    ("pakoda-items", "Veg Pakoda", 150, True, "Mixed vegetable pakodas with mint chutney.", "veg-pakoda"),
    ("pakoda-items", "Onion Pakoda", 160, True, "Crispy onion pakodas.", "onion-pakoda"),
    ("pakoda-items", "Paneer Pakoda", 200, True, "Paneer pakodas with gram flour batter.", "paneer-pakoda"),
    ("pakoda-items", "Chicken Pakoda", 300, False, "Chicken pakodas with spices.", "chicken-pakoda"),
    ("pakoda-items", "Panjabi Paneer Pakoda", 380, True, "Punjabi-style spiced paneer pakoda.", "panjabi-paneer-pakoda"),
    # BURGER & ROLLS
    ("burger-rolls", "Veg Burger", 200, True, "Vegetable patty burger with lettuce and sauce.", "veg-burger"),
    ("burger-rolls", "Veg Cheese Burger", 250, True, "Veg burger with melted cheese.", "veg-cheese-burger"),
    ("burger-rolls", "Chicken Burger", 250, False, "Chicken patty burger with lettuce and sauce.", "chicken-burger"),
    ("burger-rolls", "Chicken Cheese Burger", 300, False, "Chicken burger with melted cheese.", "chicken-cheese-burger"),
    ("burger-rolls", "Egg Katti Roll", 250, False, "Egg katti roll with onions and sauce.", "egg-katti-roll"),
    ("burger-rolls", "Chicken Katti Roll", 300, False, "Chicken katti roll with onions and sauce.", "chicken-katti-roll"),
    # BIRYANI ITEMS
    ("biryani-items", "Veg Biryani", 250, True, "Fragrant basmati rice biryani with vegetables.", "veg-biryani"),
    ("biryani-items", "Chicken Biryani", 350, False, "Chicken biryani with basmati rice.", "chicken-biryani"),
    ("biryani-items", "Paneer Biryani", 380, True, "Paneer biryani with basmati rice.", "paneer-biryani"),
    ("biryani-items", "Chicken Matka Special Biryani", 500, False, "Special matka chicken biryani.", "matka-special-biryani"),
]

# RAAT BHARI SPECIAL — premium highlighted section
RAAT_BHARI_SPECIAL = [
    ("Chicken Roast (Kg)", 900, False, "Whole chicken roast per kg with Nepali spices.", "special-chicken-roast"),
    ("Chicken Fry Wings (Kg)", 950, False, "Crispy fried chicken wings per kg.", "special-chicken-wings"),
    ("Chicken Biryani (Kg)", 850, False, "Chicken biryani per kg with basmati rice.", "special-chicken-biryani"),
    ("Matka Special C. Biryani (1.5 Kg)", 1400, False, "Matka special chicken biryani 1.5 kg family pack.", "special-matka-biryani"),
]
