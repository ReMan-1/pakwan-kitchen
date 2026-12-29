"""The Pakwan chat assistant.

A rule-based intent engine whose every factual answer is looked up live from
the database — menu, prices, availability, promotions, delivery slots and
order status (scoped to the signed-in customer, like every other view).

Kept deliberately dependency-free so it runs on any deployment; an LLM brain
can be layered on top later by replacing :func:`respond` behind the same
return contract.
"""
import re
from collections import defaultdict, deque
from time import monotonic

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Brand, Product
from apps.orders.models import Delivery, DeliverySlot, Order, Promotion

# ---------------------------------------------------------------------------
# Rate limiting (per session) — keeps the endpoint from being hammered.
# ---------------------------------------------------------------------------
_BUCKETS = defaultdict(deque)
_RATE_LIMIT = 20          # messages
_RATE_WINDOW = 60.0       # seconds


def rate_limited(session_key):
    """True when this session has exceeded the message rate."""
    now = monotonic()
    bucket = _BUCKETS[session_key]
    while bucket and now - bucket[0] > _RATE_WINDOW:
        bucket.popleft()
    if len(bucket) >= _RATE_LIMIT:
        return True
    bucket.append(now)
    return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _rs(amount):
    return f"Rs. {amount:.0f}"


def _card(product):
    return {
        "name": product.name,
        "brand": product.brand.name,
        "price": f"{product.price:.0f}",
        "veg": product.is_veg,
        "sold_out": not product.is_available,
        "url": reverse("catalog:product_detail", kwargs={"pk": product.pk}),
    }


def _products_text(products):
    return ", ".join(f"{p.name} ({_rs(p.price)})" for p in products)


# ---------------------------------------------------------------------------
# Intent handlers — each returns {reply, chips?, cards?, link?}
# ---------------------------------------------------------------------------
def _find_order(user, message):
    """Order referenced by number in the text, scoped to the signed-in user."""
    match = re.search(r"\b(PKW[0-9]+)\b", message.upper())
    if match:
        order = Order.objects.filter(number=match.group(1)).select_related("payment", "slot").first()
        if order is None:
            return None, None, "I couldn't find that order number — double-check it (looks like PKW2611150001)."
        if not user.is_authenticated:
            return None, None, (
                "For privacy I can only show order details to signed-in customers. "
                "Log in first, then ask me again."
            )
        if order.user != user:
            return None, None, "That order isn't linked to your account, so I can't share its details."
        return order, True, None
    return None, False, None


def _status_line(order):
    if order.status == Order.Status.CANCELLED:
        return f"Order {order.number} was cancelled."
    steps = [
        Order.Status.NEW,
        Order.Status.ACCEPTED,
        Order.Status.PREPARING,
        Order.Status.READY,
        Order.Status.DISPATCHED,
        Order.Status.DELIVERED,
    ]
    index = steps.index(order.status) if order.status in steps else 0
    position = f"step {index + 1} of 6"
    line = f"Order {order.number} is **{order.get_status_display()}** ({position})."
    if order.slot:
        line += f" Delivery window: {order.slot}."
    try:
        delivery = order.delivery
    except ObjectDoesNotExist:
        delivery = None
    if delivery:
        rider_name = delivery.rider.get_full_name() or delivery.rider.username
        if delivery.status == Delivery.Status.PICKED_UP:
            line += f" {rider_name} has picked it up and is on the way."
        elif delivery.status == Delivery.Status.ASSIGNED:
            line += f" Rider {rider_name} is assigned and will collect it shortly."
        elif delivery.status == Delivery.Status.FAILED:
            line += " The last delivery attempt failed — we are arranging another rider."
    # payment is a OneToOne — absent when the checkout never completed.
    try:
        payment = order.payment
    except ObjectDoesNotExist:
        payment = None
    if payment:
        line += f" Payment: {payment.get_method_display()} · {payment.get_status_display()}."
    line += f" Total: {_rs(order.total)}."
    return line


def handle_track(user, message):
    order, found, error = _find_order(user, message)
    if error:
        return {"reply": error}
    if order:
        return {
            "reply": _status_line(order),
            "link": {"href": reverse("orders:tracking", kwargs={"number": order.number}), "label": "Open tracking page"},
            "chips": ["My orders", "Offers"],
        }
    # No number given — guide the user.
    if user.is_authenticated:
        latest = (
            Order.objects.filter(user=user)
            .exclude(status=Order.Status.CANCELLED)
            .select_related("payment", "slot")
            .order_by("-created_at")
            .first()
        )
        if latest:
            return {
                "reply": (
                    f"Your most recent order is {latest.number}. {_status_line(latest)} "
                    "Or give me an order number (e.g. “track PKW2611150001”)."
                ),
                "link": {"href": reverse("orders:tracking", kwargs={"number": latest.number}), "label": "Track it live"},
                "chips": ["My orders", "What's on the menu?"],
            }
        return {"reply": "You haven't placed an order yet — want to see the menu?", "chips": ["What's on the menu?", "Show offers"]}
    return {
        "reply": "I can track orders for signed-in customers. Log in, or give me an order number after you do.",
        "chips": ["What's on the menu?", "Show offers"],
    }


def handle_menu(user, message):
    text = message.lower()
    products = Product.objects.filter(is_available=True).select_related("brand")

    non_veg = re.search(r"\bnon[- ]?veg", text)
    veg = re.search(r"\bveg(?:etarian)?\b", text) and not non_veg
    if veg:
        products = products.filter(is_veg=True)
    elif non_veg:
        products = products.filter(is_veg=False)

    # Brand filter — match any brand name (or its first word) in the text.
    for brand in Brand.objects.filter(is_active=True):
        first = brand.name.lower().split()[0]
        if brand.name.lower() in text or (len(first) > 3 and first in text):
            products = products.filter(brand=brand)
            break

    # "under 250" / "below Rs 300" price ceiling.
    price = re.search(r"(?:under|below|less than|upto|up to)\s*(?:rs\.?\s*)?(\d{2,5})", text)
    if price:
        products = products.filter(price__lte=price.group(1))

    # Category-ish keywords.
    category_words = {
        "momo": "momo", "dumpling": "dumpling",
        "thali": "thali", "burger": "burger", "chowmein": "chowmein",
        "noodle": "chowmein", "brownie": "brownie", "dessert": "dessert",
        "shake": "shake", "cheesecake": "cheesecake", "drink": "drink",
    }
    for word, needle in category_words.items():
        if word in text:
            products = products.filter(name__icontains=needle)
            break

    count = products.count()
    if count == 0:
        return {
            "reply": "Nothing on the menu matches that right now — stock changes through the day.",
            "chips": ["Show popular dishes", "Veg only", "Under Rs. 200"],
        }

    sample = list(products.order_by("price")[:4])
    more = count - len(sample)
    reply = f"{count} dish{'es' if count != 1 else ''} available"
    if veg:
        reply += " (veg only)"
    reply += f": {_products_text(sample)}."
    if more > 0:
        reply += f" Plus {more} more on the menu page."
    return {
        "reply": reply,
        "cards": [_card(p) for p in sample],
        "link": {"href": reverse("catalog:menu"), "label": "Open the full menu"},
        "chips": ["Show popular dishes", "Show offers", "Delivery charge?"],
    }


def handle_popular(user, message=None):
    featured = Product.objects.filter(is_available=True, is_featured=True).select_related("brand")[:4]
    if not featured:
        featured = Product.objects.filter(is_available=True).order_by("?")[:4]
    return {
        "reply": f"Kitchen favourites right now: {_products_text(featured)}.",
        "cards": [_card(p) for p in featured],
        "link": {"href": reverse("catalog:menu"), "label": "Browse everything"},
        "chips": ["Show offers", "Delivery charge?"],
    }


def handle_price(user, message):
    text = message.lower()
    # Try to find the dish whose name shares the most words with the message.
    best, score = None, 0
    for product in Product.objects.select_related("brand"):
        words = [w for w in re.split(r"\W+", product.name.lower()) if len(w) > 2]
        hits = sum(1 for w in words if w in text)
        if hits > score:
            best, score = product, hits
    if not best:
        return None
    state = "in stock" if best.is_available else "**sold out** right now"
    return {
        "reply": (
            f"{best.name} ({best.brand.name}) costs **{_rs(best.price)}** and is {state}. "
            "Every dish is customisable — spice level, add-ons and extras at checkout."
        ),
        "link": {"href": reverse("catalog:product_detail", kwargs={"pk": best.pk}), "label": f"View {best.name}"},
        "chips": ["What's on the menu?", "Show offers"],
    }


def handle_promos(user, message=None):
    today = timezone.localdate()
    promos = Promotion.objects.filter(is_active=True)
    lines = []
    for promo in promos:
        if promo.valid_from and promo.valid_from > today:
            continue
        if promo.valid_to and promo.valid_to < today:
            continue
        if promo.discount_type == Promotion.DiscountType.PERCENT:
            cap = f", max {_rs(promo.max_discount)}" if promo.max_discount else ""
            lines.append(f"**{promo.code}** — {promo.discount_value:.0f}% off{cap}")
        elif promo.discount_type == Promotion.DiscountType.FIXED:
            lines.append(f"**{promo.code}** — flat {_rs(promo.discount_value)} off")
        else:
            lines.append(f"**{promo.code}** — free delivery")
        if promo.free_delivery and promo.discount_type == Promotion.DiscountType.PERCENT:
            lines[-1] += " + free delivery"
        if promo.min_subtotal:
            lines[-1] += f" on subtotals of {_rs(promo.min_subtotal)}+"
    if not lines:
        return {"reply": "No active promotions at the moment — check back soon.", "chips": ["What's on the menu?"]}
    return {
        "reply": "Active promo codes — apply them in your cart: " + "; ".join(lines) + ".",
        "link": {"href": reverse("catalog:offers"), "label": "All offers"},
        "chips": ["Delivery charge?", "What's on the menu?"],
    }


def handle_delivery(user, message=None):
    fee = settings.DELIVERY_FEE
    free = settings.FREE_DELIVERY_ABOVE
    return {
        "reply": (
            f"Delivery is a flat **{_rs(fee)}** anywhere in Kathmandu, and **free** "
            f"once your subtotal reaches {_rs(free)}. You pick a 1-hour delivery window at checkout — "
            "capacity is live, sold-out windows disappear automatically."
        ),
        "chips": ["Today's delivery slots", "Payment options", "Show offers"],
    }


def handle_slots(user, message=None):
    slots = (
        DeliverySlot.objects.filter(is_active=True)
        .order_by("date", "start_time")[:6]
    )
    today = timezone.localdate()
    upcoming = [s for s in slots if s.date >= today and s.remaining > 0][:4]
    if not upcoming:
        return {"reply": "All delivery windows are booked out right now — new slots open up daily.", "chips": ["Delivery charge?"]}
    text = ", ".join(f"{s.date:%a %d %b} {s.start_time:%H:%M}–{s.end_time:%H:%M} ({s.remaining} left)" for s in upcoming)
    return {
        "reply": f"Next open delivery windows: {text}. Pick one at checkout.",
        "chips": ["Delivery charge?", "What's on the menu?"],
    }


def handle_payments(user, message=None):
    return {
        "reply": (
            "We take **Cash on Delivery** always. eSewa and Khalti appear at checkout once "
            "their merchant keys are configured — the form greys out anything not active on the server."
        ),
        "chips": ["Delivery charge?", "Track my order"],
    }


def handle_about(user, message=None):
    return {
        "reply": (
            "**Pakwan** is a multi-brand cloud kitchen in Balaju, Kathmandu. Five specialist brands — "
            "Momo Junction, Thakali Ghar, Burger Lab, Chowmein Express and Sweet Treats — cook from one "
            "central kitchen, so you can order across all of them in a single cart with a single delivery."
        ),
        "link": {"href": reverse("catalog:brands"), "label": "Meet the brands"},
        "chips": ["What's on the menu?", "Delivery charge?", "Show offers"],
    }


def handle_hours(user, message=None):
    return {
        "reply": "We cook from **10:00 to 21:00 daily** at our central kitchen in Balaju, Kathmandu 44600.",
        "chips": ["Delivery charge?", "Contact support"],
    }


def handle_contact(user, message=None):
    return {
        "reply": "For anything I can't handle, call the hotline **01-4XXXXXX** (10:00–21:00) or leave a message on the contact page — the team replies by email.",
        "link": {"href": reverse("catalog:contact"), "label": "Contact page"},
        "chips": ["What's on the menu?"],
    }


def handle_my_orders(user, message=None):
    if not user.is_authenticated:
        return {
            "reply": "Log in and I'll pull up your orders, their live status and any payment retries.",
            "chips": ["What's on the menu?", "Show offers"],
        }
    count = Order.objects.filter(user=user).count()
    if not count:
        return {"reply": "No orders on your account yet — your first feast is a click away.", "chips": ["What's on the menu?", "Show popular dishes"]}
    return {
        "reply": f"You have **{count} order{'s' if count != 1 else ''}** on your account. Ask me “track my order” or open the list.",
        "link": {"href": reverse("orders:my_orders"), "label": "My orders"},
        "chips": ["Track my order", "Show offers"],
    }


def handle_help(user, message=None):
    return {
        "reply": (
            "I can help with: the **menu** and prices, **veg options**, dishes **under a budget**, "
            "**promo codes**, **delivery fees and windows**, **payment methods**, and **tracking your orders**. "
            "Try: “show veg momo under 250” or “track PKW2611150001”."
        ),
        "chips": ["What's on the menu?", "Show offers", "Delivery charge?", "Track my order"],
    }


def handle_greeting(user, message=None):
    name = user.first_name if user.is_authenticated and user.first_name else ""
    hello = f"Namaste{name and ', ' + name}!"
    return {
        "reply": f"{hello} I'm the Pakwan kitchen assistant. I can show the menu, find dishes under a budget, "
                 "share promo codes, track your orders, or suggest food for your mood. What are you craving?",
        "chips": ["What's on the menu?", "Show popular dishes", "Show offers", "Track my order", "Food for my mood"],
    }


def handle_thanks(user, message=None):
    return {"reply": "Anytime! Enjoy your meal. 🥟", "chips": ["What's on the menu?", "Show offers"]}


def handle_fallback(user, message=None):
    return {
        "reply": "I'm a kitchen assistant, so I'm best at menu, offers, delivery, orders and mood-based suggestions — try one of these:",
        "chips": ["What's on the menu?", "Show offers", "Delivery charge?", "Track my order", "Food for my mood", "Contact support"],
    }


def handle_mood(user, message=None):
    """Suggest dishes based on the user's mood using live menu data."""
    text = (message or "").lower()

    # "Surprise me" — random mood pick.
    if "surprise me" in text:
        import random
        mood_picker = ["happy", "sad", "tired", "excited", "bored", "light"]
        chosen = random.choice(mood_picker)
        return handle_mood(user, f"i'm {chosen}")

    # Mood keyword groups -> query filters and dish cues.
    mood_groups = [
        # (patterns, query_kwargs, reply_intro, fallback_cuisine)
        (
            ["happy", "celebrat", "party", "festive", "treat", "cheat day", "indulgent"],
            {},
            "Let's celebrate! Try something rich and festive:",
            ["pizza", "burger", "biryani"],
        ),
        (
            ["sad", "comfort", "comforting", "cuddle", "down", "blue"],
            {"is_veg": True},
            "Comfort food on the way — warm and soothing:",
            ["momo", "thali", "chowmein"],
        ),
        (
            ["tired", "stressed", "exhausted", "long day", "worn out"],
            {},
            "Something hearty to recharge you:",
            ["thali", "curry", "biryani"],
        ),
        (
            ["excited", "adventurous", "new", "try something", "different"],
            {},
            "Ready for something exciting? Try:",
            ["sushi", "taco", "pizza"],
        ),
        (
            ["bored", "same old", "routine"],
            {},
            "Let's shake things up — how about:",
            ["burger", "pizza", "taco"],
        ),
        (
            ["light", "healthy", "clean", "fresh", "salad", "not heavy"],
            {"is_veg": True},
            "Light and fresh picks:",
            ["veg", "sushi", "salad"],
        ),
    ]

    matched = None
    for patterns, filters, intro, fallback_cuisines in mood_groups:
        if any(p in text for p in patterns):
            matched = (filters, intro, fallback_cuisines)
            break

    if not matched:
        # Generic "mood" without a specific emotion — offer a mood picker.
        return {
            "reply": "I can suggest food for your mood! Are you feeling happy, sad, tired, excited, bored, or in the mood for something light?",
            "chips": ["I'm happy", "I'm sad", "I'm tired", "I'm excited", "I'm bored", "Something light", "Surprise me!"],
        }

    filters, intro, fallback_cuisines = matched
    products = Product.objects.filter(is_available=True, **filters).select_related("brand")

    # Narrow by fallback cuisine keywords if no stronger match.
    cuisine_q = None
    from django.db.models import Q
    for c in fallback_cuisines:
        q = Q(name__icontains=c)
        cuisine_q = q if cuisine_q is None else cuisine_q | q
    if cuisine_q is not None:
        products = products.filter(cuisine_q)

    if not products.count():
        products = Product.objects.filter(is_available=True).select_related("brand")

    sample = list(products.order_by("price")[:4])
    reply = f"{intro} {_products_text(sample)}."
    return {
        "reply": reply,
        "cards": [_card(p) for p in sample],
        "link": {"href": reverse("catalog:menu"), "label": "Open the full menu"},
        "chips": ["What's on the menu?", "Show popular dishes", "Food for my mood", "Surprise me!"],
    }


# ---------------------------------------------------------------------------
# Intent routing (order matters — most specific first)
# ---------------------------------------------------------------------------
_TRACK = re.compile(r"track|where.*(order)|order.*status|status.*(order)|\bPKW\s?\w*\b|\bdeliver.*status\b", re.I)
_PROMO = re.compile(r"promo|coupon|discount|offer|voucher|code", re.I)
_SLOTS = re.compile(r"slot|window|time slot|delivery time|schedule", re.I)
_DELIVERY_FEE = re.compile(r"delivery (charge|fee|cost)|shipping|how much.*deliver", re.I)
_PRICE = re.compile(r"(price|cost|how much|rate)\b", re.I)
_PAYMENTS = re.compile(r"payment|pay\b|cod|cash on delivery|esewa|khalti|card", re.I)
_ORDERS = re.compile(r"my (order|purchase)|order history|past order", re.I)
_MENU = re.compile(r"menu|what.*(have|got|available)|show me|craving|eat|food|dish|dishes|hungry|recommend|popular|best|suggest", re.I)
_VEG = re.compile(r"veg", re.I)
_HOURS = re.compile(r"hour|open|close|when.*open|timing|location|where are you|address", re.I)
_CONTACT = re.compile(r"contact|support|complain|complaint|hotline|phone|call|agent|human|staff", re.I)
_ABOUT = re.compile(r"about|who are you|what is pakwan", re.I)
_GREET = re.compile(r"^(hi|hii+|hello|hey|namaste|namaskar|good (morning|afternoon|evening))\b", re.I)
_THANKS = re.compile(r"thank|thanks|dhanyabad|great|awesome|bye|goodbye|cya", re.I)
_MOOD = re.compile(r"mood|feel|feeling|craving|in the mood|comfort food|cheat day|treat myself|light meal|suggest.*food|surprise me|i'?m (happy|sad|tired|excited|bored)|i am (happy|sad|tired|excited|bored)|food for my mood", re.I)


def respond(user, message, session=None):
    """Return the assistant's answer dict for one user message."""
    text = (message or "").strip()
    if not text:
        return handle_help(user)

    # Order tracking with an explicit number always wins.
    order, _, error = _find_order(user, text)
    if error:
        return {"reply": error}
    if order:
        return handle_track(user, text)

    if _PROMO.search(text):
        return handle_promos(user)
    if _SLOTS.search(text):
        return handle_slots(user)
    if _DELIVERY_FEE.search(text) or re.search(r"\bdeliver(y|ing)\b", text, re.I):
        return handle_delivery(user)
    if _TRACK.search(text):
        return handle_track(user, text)
    if _PAYMENTS.search(text):
        return handle_payments(user)
    if _ORDERS.search(text):
        return handle_my_orders(user)
    # Price questions only — otherwise "what momo do you have?" would be
    # hijacked into a single-dish price answer instead of a menu listing.
    if _PRICE.search(text):
        priced = handle_price(user, text)
        if priced:
            return priced

    if _HOURS.search(text):
        return handle_hours(user)
    if _CONTACT.search(text):
        return handle_contact(user)
    if _ABOUT.search(text):
        return handle_about(user)
    if _MOOD.search(text):
        return handle_mood(user, text)
    if _VEG.search(text) or _MENU.search(text):
        return handle_menu(user, text)
    if _GREET.match(text):
        return handle_greeting(user)
    if _THANKS.search(text):
        return handle_thanks(user)
    return handle_fallback(user)
