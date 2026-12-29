"""Business services: cart management, pricing, promotions, order lifecycle.

Rules enforced here (never in the browser):
  * prices are recomputed from Product.price + Option.price_delta
  * totals = subtotal - discount + delivery fee
  * promotions are validated against live windows/limits
  * order status changes follow Order.FLOW, with side effects:
      - PREPARING  → inventory consumed
      - CANCELLED  → inventory returned (if already consumed)
      - DELIVERED  → COD payment marked PAID
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory import services as inventory_services

from apps.catalog.models import Option, Product

from .models import Cart, CartItem, Delivery, DeliverySlot, Order, Payment, Promotion

SESSION_CART_KEY = "pakwan_cart"
SESSION_PROMO_KEY = "pakwan_promo"
MAX_QTY = 99
TWO_PLACES = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def unit_price_for(product, options) -> Decimal:
    """Server-side unit price: base price plus every chosen option delta."""
    return money(product.price) + money(sum(o.price_delta for o in options))


# =============================================================================
# Cart
# =============================================================================
class CartService:
    """Works with the session cart (guests) and the DB cart (customers)."""

    # ---- session cart ------------------------------------------------------
    @staticmethod
    def read_session_cart(session):
        """Return validated session lines [{p, o, q}] dropping bad entries."""
        raw = session.get(SESSION_CART_KEY) or []
        clean = []
        for entry in raw:
            try:
                product = Product.objects.select_related("brand").get(pk=int(entry["p"]))
                if not product.is_available or not product.brand.is_active:
                    continue
                option_ids = [int(x) for x in entry.get("o", [])]
                options = CartService.validate_options(product, option_ids)
                qty = max(1, min(int(entry.get("q", 1)), MAX_QTY))
            except (KeyError, ValueError, TypeError, Product.DoesNotExist):
                continue
            clean.append({"p": product.pk, "o": [o.id for o in options], "q": qty})
        return clean

    @staticmethod
    def write_session_cart(session, items):
        session[SESSION_CART_KEY] = items
        session.modified = True

    # ---- options validation -----------------------------------------------
    @staticmethod
    def validate_options(product, option_ids):
        """Return the valid Option objects for *option_ids*.

        Options that do not belong to this product raise ValidationError.
        Required groups the caller skipped are auto-filled with their default
        option, so a quick "Add" from a menu card is always a valid choice.
        """
        groups = list(product.option_groups.prefetch_related("options"))
        if not groups:
            return []
        try:
            ids = [int(x) for x in (option_ids or [])]
        except (TypeError, ValueError):
            raise ValidationError("Invalid option selection.")

        # id -> (group, option) across every group of this product
        catalog_map = {}
        for group in groups:
            for option in group.options.all():
                catalog_map[option.id] = (group, option)

        unknown = [i for i in ids if i not in catalog_map]
        if unknown:
            raise ValidationError("Invalid option selected.")

        ids = list(dict.fromkeys(ids))  # de-duplicate, keep order
        selected, per_group_count = [], {}
        for option_id in ids:
            group, option = catalog_map[option_id]
            per_group_count[group.id] = per_group_count.get(group.id, 0) + 1
            if per_group_count[group.id] > group.max_select:
                raise ValidationError(f"'{group.name}' allows at most {group.max_select} selection(s).")
            selected.append(option)

        # Fill required groups with their default when the caller skipped them.
        for group in groups:
            if per_group_count.get(group.id, 0) >= max(group.min_select, 1 if group.is_required else 0):
                continue
            options = list(group.options.all())
            if not options:
                continue
            needed = max(group.min_select if not group.is_required else 1, 0) - per_group_count.get(group.id, 0)
            for _ in range(max(needed, 1) if group.is_required else needed):
                if per_group_count.get(group.id, 0) >= max(group.min_select, 1 if group.is_required else 0):
                    break
                default = next((o for o in options if o.is_default), options[0])
                if default.id in {o.id for o in selected}:
                    break
                selected.append(default)
                per_group_count[group.id] = per_group_count.get(group.id, 0) + 1

        return selected

    # ---- mutations ---------------------------------------------------------
    @classmethod
    def add(cls, request, product, option_ids, qty=1):
        """Add an item to whichever cart applies. Returns (ok, message)."""
        qty = max(1, min(int(qty or 1), MAX_QTY))
        if not product.is_available:
            return False, f"'{product.name}' is currently sold out."
        if not product.brand.is_active:
            return False, f"'{product.name}' is not available right now."
        try:
            options = cls.validate_options(product, option_ids)
        except ValidationError as exc:
            return False, "; ".join(exc.messages)

        if request.user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(user=request.user)
            cls._db_add(cart, product, options, qty)
        else:
            items = cls.read_session_cart(request.session)
            option_key = sorted(o.id for o in options)
            for entry in items:
                if entry["p"] == product.pk and entry["o"] == option_key:
                    entry["q"] = min(entry["q"] + qty, MAX_QTY)
                    break
            else:
                items.append({"p": product.pk, "o": option_key, "q": qty})
            cls.write_session_cart(request.session, items)
        return True, f"Added {qty} × {product.name} to your cart."

    @staticmethod
    def _db_add(cart, product, options, qty):
        option_ids = sorted(o.id for o in options)
        # Lock the cart row so concurrent "Add" requests serialize — prevents
        # two requests from both passing the dedup check and creating duplicate
        # CartItem rows for the same product + options.
        with transaction.atomic():
            cart = Cart.objects.select_for_update().get(pk=cart.pk)
            for item in cart.items.all():
                if item.product_id == product.pk and sorted(item.options.values_list("id", flat=True)) == option_ids:
                    item.quantity = min(item.quantity + qty, MAX_QTY)
                    item.save(update_fields=["quantity"])
                    return
            item = CartItem.objects.create(cart=cart, product=product, quantity=qty)
            if options:
                item.options.set(options)

    @classmethod
    def update(cls, request, ref, qty):
        """Change quantity of one line. ref is pk (DB) or index (session)."""
        qty = int(qty)
        if request.user.is_authenticated:
            item = CartItem.objects.filter(pk=ref, cart__user=request.user).select_related("product").first()
            if not item:
                return False, "That cart line no longer exists."
            if qty <= 0:
                item.delete()
            else:
                item.quantity = min(qty, MAX_QTY)
                item.save(update_fields=["quantity"])
        else:
            items = cls.read_session_cart(request.session)
            index = int(ref)
            if not 0 <= index < len(items):
                return False, "That cart line no longer exists."
            if qty <= 0:
                items.pop(index)
            else:
                items[index]["q"] = min(qty, MAX_QTY)
            cls.write_session_cart(request.session, items)
        return True, "Cart updated."

    @classmethod
    def remove(cls, request, ref):
        return cls.update(request, ref, 0)

    @classmethod
    def clear(cls, request):
        if request.user.is_authenticated:
            cart = Cart.objects.filter(user=request.user).first()
            if cart:
                cart.items.all().delete()
        cls.write_session_cart(request.session, [])
        if SESSION_PROMO_KEY in request.session:
            del request.session[SESSION_PROMO_KEY]
            request.session.modified = True

    # ---- reading / pricing --------------------------------------------------
    @classmethod
    def lines(cls, request):
        """Cart lines with server-computed prices."""
        result = []
        if request.user.is_authenticated:
            cart = Cart.objects.filter(user=request.user).prefetch_related("items__product", "items__options").first()
            if not cart:
                return result
            items = cart.items.select_related("product", "product__brand").prefetch_related("options")
            for item in items:
                options = item.option_list()
                result.append(
                    {
                        "ref": item.pk,
                        "product": item.product,
                        "options": options,
                        "options_label": ", ".join(o.name for o in options),
                        "qty": item.quantity,
                        "unit_price": unit_price_for(item.product, options),
                        "line_total": unit_price_for(item.product, options) * item.quantity,
                        "is_available": item.product.is_available,
                    }
                )
        else:
            for index, entry in enumerate(cls.read_session_cart(request.session)):
                product = Product.objects.select_related("brand").get(pk=entry["p"])
                option_objs = list(Option.objects.filter(id__in=entry["o"]).select_related("group"))
                result.append(
                    {
                        "ref": index,
                        "product": product,
                        "options": option_objs,
                        "options_label": ", ".join(o.name for o in option_objs),
                        "qty": entry["q"],
                        "unit_price": unit_price_for(product, option_objs),
                        "line_total": unit_price_for(product, option_objs) * entry["q"],
                        "is_available": product.is_available,
                    }
                )
        return result

    @classmethod
    def snapshot(cls, request, strict=True):
        """[{product, options, qty}] for order placement — raises when a line
        became unavailable between add and checkout."""
        lines = cls.lines(request)
        problems = []
        snapshot = []
        for line in lines:
            if not line["is_available"]:
                problems.append(f"'{line['product'].name}' just sold out — remove it to continue.")
                continue
            snapshot.append(
                {"product": line["product"], "options": line["options"], "qty": line["qty"]}
            )
        if strict and problems:
            raise ValidationError(" ".join(problems))
        return snapshot, lines

    @classmethod
    def count(cls, request) -> int:
        return sum(line["qty"] for line in cls.lines(request))

    @classmethod
    def subtotal(cls, request) -> Decimal:
        return money(sum((line["line_total"] for line in cls.lines(request)), Decimal("0")))

    @classmethod
    def merge_session_cart(cls, request):
        """On login: fold every session line into the persistent DB cart."""
        if not request.user.is_authenticated:
            return
        items = cls.read_session_cart(request.session)
        if not items:
            return
        cart, _ = Cart.objects.get_or_create(user=request.user)
        for entry in items:
            product = Product.objects.get(pk=entry["p"])
            options = list(Option.objects.filter(id__in=entry["o"]))
            cls._db_add(cart, product, options, entry["q"])
        cls.write_session_cart(request.session, [])

    @classmethod
    def totals(cls, request, order_type="delivery"):
        """Full price breakdown including promo and delivery fee."""
        lines = cls.lines(request)
        subtotal = money(sum((l["line_total"] for l in lines), Decimal("0")))
        count = sum(l["qty"] for l in lines)

        promo = None
        discount = Decimal("0")
        code = request.session.get(SESSION_PROMO_KEY, "")
        if code and subtotal > 0:
            promo, discount, error = PromoService.validate(code, subtotal)
            if error:
                promo, discount = None, Decimal("0")

        delivery_fee = Decimal("0")
        if order_type == Order.OrderType.DELIVERY and subtotal > 0:
            if promo and promo.free_delivery:
                delivery_fee = Decimal("0")
            elif subtotal >= Decimal(str(settings.FREE_DELIVERY_ABOVE)):
                delivery_fee = Decimal("0")
            else:
                delivery_fee = money(settings.DELIVERY_FEE)

        total = money(subtotal - discount + delivery_fee)
        return {
            "count": count,
            "lines": lines,
            "subtotal": subtotal,
            "discount": discount,
            "delivery_fee": delivery_fee,
            "total": total,
            "promo": promo,
            "promo_code": code if promo else "",
        }


# =============================================================================
# Promotions
# =============================================================================
class PromoService:
    @staticmethod
    def base_queryset():
        return Promotion.objects.all()

    @staticmethod
    def normalize(code):
        return (code or "").strip().upper()

    @staticmethod
    def get(code):
        return Promotion.objects.filter(code=PromoService.normalize(code)).first()

    @staticmethod
    def compute_discount(promo, subtotal) -> Decimal:
        if promo.discount_type == Promotion.DiscountType.PERCENT:
            discount = subtotal * promo.discount_value / Decimal("100")
            if promo.max_discount:
                discount = min(discount, promo.max_discount)
        else:
            discount = min(promo.discount_value, subtotal)
        return money(discount)

    @staticmethod
    def validate(code, subtotal, today=None):
        """Returns (promotion, discount, error_message). Exactly one of promo/error."""
        promo = PromoService.get(code)
        if not promo:
            return None, Decimal("0"), f"Promo code '{code}' does not exist."
        if not promo.is_live(today):
            return None, Decimal("0"), f"Promo code '{promo.code}' is no longer available."
        if subtotal < promo.min_subtotal:
            return (
                None,
                Decimal("0"),
                f"'{promo.code}' requires a subtotal of at least Rs. {promo.min_subtotal:g}.",
            )
        return promo, PromoService.compute_discount(promo, subtotal), ""

    @staticmethod
    @transaction.atomic
    def mark_used(promo):
        Promotion.objects.select_for_update().filter(pk=promo.pk).update(
            times_used=promo.times_used + 1
        )


# =============================================================================
# Delivery slots
# =============================================================================
class SlotService:
    @staticmethod
    def bookable_slots(days=7):
        """Upcoming slots with remaining capacity, soonest first.

        Returns a QuerySet (usable directly as a ModelChoiceField queryset):
        active, within the horizon, not fully booked, window not already over.
        """
        today = timezone.localdate()
        horizon = today + timezone.timedelta(days=days - 1)
        now_time = timezone.localtime().time()
        return (
            DeliverySlot.objects.filter(is_active=True, date__gte=today, date__lte=horizon)
            .annotate(booked=Count("orders", filter=~Q(orders__status=Order.Status.CANCELLED)))
            .filter(booked__lt=F("capacity"))
            .filter(Q(date__gt=today) | Q(end_time__gt=now_time))
            .order_by("date", "start_time")
        )

    @staticmethod
    def validate_booking(slot_ref, order_type):
        if order_type == Order.OrderType.PICKUP:
            return None
        if not slot_ref:
            raise ValidationError("Please choose a delivery slot.")
        # ModelChoiceField hands us a DeliverySlot instance; callers may pass a pk.
        pk = getattr(slot_ref, "pk", slot_ref)
        slot = DeliverySlot.objects.filter(pk=pk, is_active=True).first()
        if not slot:
            raise ValidationError("That delivery slot is no longer available.")
        if not slot.is_bookable:
            raise ValidationError("That delivery slot is fully booked — please pick another.")
        today = timezone.localdate()
        if not (today <= slot.date <= today + timezone.timedelta(days=6)):
            raise ValidationError("Delivery slots are limited to the next 7 days.")
        if slot.date == today and slot.end_time <= timezone.localtime().time():
            raise ValidationError("That delivery window has already passed.")
        return slot


# =============================================================================
# Orders
# =============================================================================
class OrderService:
    @staticmethod
    def generate_number():
        prefix = getattr(settings, "ORDER_NUMBER_PREFIX", "PKW")
        base = f"{prefix}{timezone.localdate():%y%m%d}"
        seq = 1
        last = Order.objects.filter(number__startswith=base).order_by("-number").first()
        if last:
            try:
                seq = int(last.number[-4:]) + 1
            except ValueError:
                seq = 1
        while Order.objects.filter(number=f"{base}{seq:04d}").exists():
            seq += 1
        return f"{base}{seq:04d}"

    @staticmethod
    def price_snapshot(items, promo, order_type):
        """Compute subtotal/discount/delivery/total for a snapshot."""
        subtotal = Decimal("0")
        for item in items:
            subtotal += unit_price_for(item["product"], item["options"]) * item["qty"]
        subtotal = money(subtotal)

        discount = Decimal("0")
        if promo:
            discount = PromoService.compute_discount(promo, subtotal)

        delivery_fee = Decimal("0")
        if order_type == Order.OrderType.DELIVERY:
            if promo and promo.free_delivery:
                delivery_fee = Decimal("0")
            elif subtotal >= Decimal(str(settings.FREE_DELIVERY_ABOVE)):
                delivery_fee = Decimal("0")
            else:
                delivery_fee = money(settings.DELIVERY_FEE)

        return subtotal, discount, delivery_fee, money(subtotal - discount + delivery_fee)

    @classmethod
    @transaction.atomic
    def place_order(cls, *, user, items, promo_code, cleaned):
        """Create Order + OrderItems + Payment atomically.

        *items*: [{product, options, qty}] from CartService.snapshot (strict).
        *cleaned*: validated CheckoutForm.cleaned_data.
        Returns (order, payment).
        """
        if not items:
            raise ValidationError("Your cart is empty.")

        order_type = cleaned["order_type"]
        slot = SlotService.validate_booking(cleaned.get("slot"), order_type)
        if order_type == Order.OrderType.DELIVERY and not cleaned.get("delivery_address"):
            raise ValidationError("A delivery address is required.")

        # Re-check availability inside the transaction.
        for item in items:
            if not item["product"].is_available:
                raise ValidationError(f"'{item['product'].name}' just sold out.")

        promo = None
        if promo_code:
            subtotal_preview, _, _, _ = cls.price_snapshot(items, None, order_type)
            promo, _, error = PromoService.validate(promo_code, subtotal_preview)
            if error:
                raise ValidationError(error)

        subtotal, discount, delivery_fee, total = cls.price_snapshot(items, promo, order_type)

        order = Order.objects.create(
            number=cls.generate_number(),
            user=user,
            status=Order.Status.NEW,
            order_type=order_type,
            customer_name=cleaned["customer_name"].strip(),
            phone=cleaned["phone"].strip(),
            delivery_address=cleaned.get("delivery_address", "").strip(),
            notes=cleaned.get("notes", "").strip()[:255],
            subtotal=subtotal,
            discount_amount=discount,
            delivery_fee=delivery_fee,
            total=total,
            promo=promo,
            promo_code=promo.code if promo else "",
            slot=slot,
        )

        for item in items:
            options_label = ", ".join(o.name for o in item["options"])
            unit = unit_price_for(item["product"], item["options"])
            order.items.create(
                product=item["product"],
                product_name=item["product"].name,
                brand_name=item["product"].brand.name,
                unit_price=unit,
                quantity=item["qty"],
                options_text=options_label[:255],
                line_total=unit * item["qty"],
            )

        payment = Payment.objects.create(
            order=order,
            method=cleaned["payment_method"],
            amount=total,
            status=Payment.Status.PENDING,
        )

        if promo:
            PromoService.mark_used(promo)

        # Persist contact details onto the profile for next time.
        if cleaned.get("save_details"):
            user.phone = order.phone
            user.address = order.delivery_address or user.address
            user.save(update_fields=["phone", "address"])

        # Empty the cart that was ordered.
        cart = Cart.objects.filter(user=user).first()
        if cart:
            cart.items.all().delete()
        return order, payment

    @staticmethod
    def suggest_eta(order) -> int:
        prep = [i.product.prep_minutes for i in order.items.select_related("product")]
        return (max(prep) if prep else 15) + 10

    @classmethod
    @transaction.atomic
    def transition(cls, order, new_status, actor=None):
        """Move an order to *new_status* with all side effects, atomically."""
        new_status = str(getattr(new_status, "value", new_status))
        allowed = set(Order.FLOW.get(order.status, set()))
        if new_status not in allowed:
            raise ValidationError(
                f"Illegal transition: {order.get_status_display()} → {Order.Status(new_status).label}."
            )

        order.status = new_status

        if new_status == Order.Status.PREPARING:
            inventory_services.consume_for_order(order, actor=actor)
            if not order.eta_minutes:
                order.eta_minutes = cls.suggest_eta(order)
        elif new_status == Order.Status.ACCEPTED:
            if not order.eta_minutes:
                order.eta_minutes = cls.suggest_eta(order)
        elif new_status == Order.Status.CANCELLED:
            if order.inventory_consumed_at:
                inventory_services.return_for_cancelled_order(order, actor=actor)
        elif new_status == Order.Status.DELIVERED:
            payment = getattr(order, "payment", None)
            if payment and payment.method == Payment.Method.COD and payment.status == Payment.Status.PENDING:
                payment.status = Payment.Status.PAID
                payment.paid_at = timezone.now()
                payment.save(update_fields=["status", "paid_at", "updated_at"])
            # Award loyalty points: 1 point per Rs. 100 spent
            points_earned = int(order.total // 100)
            if points_earned > 0:
                order.user.add_loyalty_points(points_earned)

        order.save()
        return order

    @classmethod
    @transaction.atomic
    def assign(cls, order, staff_user=None, eta_minutes=None, priority=None):
        if staff_user is not None:
            if not staff_user.is_kitchen_staff:
                raise ValidationError("Selected user is not kitchen staff.")
            order.assigned_to = staff_user
        if eta_minutes is not None:
            try:
                eta = int(eta_minutes)
            except (TypeError, ValueError):
                raise ValidationError("ETA must be a number of minutes.")
            if not 0 < eta <= 180:
                raise ValidationError("ETA must be between 1 and 180 minutes.")
            order.eta_minutes = eta
        if priority:
            if priority not in Order.Priority.values:
                raise ValidationError("Unknown priority.")
            order.priority = priority
        order.save(update_fields=["assigned_to", "eta_minutes", "priority"])
        return order


# =============================================================================
# Rider delivery
# =============================================================================
class DeliveryService:
    """Assign riders to dispatched orders and walk the hand-off flow.

    Everything is validated and atomic: an order must be DISPATCHED to be
    assignable, status moves follow Delivery.FLOW, and marking DELIVERED runs
    OrderService.transition so the order ledger and COD settlement stay in sync.
    """

    @staticmethod
    def unassigned_orders():
        """Dispatched orders that still need a rider (failed ones included)."""
        dispatched = Order.objects.filter(status=Order.Status.DISPATCHED)
        return [
            order
            for order in dispatched.select_related("slot", "payment").order_by("-created_at")
            if getattr(order, "delivery", None) is None or order.delivery.status == Delivery.Status.FAILED
        ]

    @staticmethod
    def active_deliveries():
        return (
            Delivery.objects.filter(status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP])
            .select_related("order", "rider", "order__slot", "order__payment")
            .order_by("-assigned_at")
        )

    @classmethod
    @transaction.atomic
    def assign(cls, order, rider, notes=""):
        """Attach *rider* to a dispatched order, or hand a failed run to someone new."""
        if rider is None or rider.role not in {
            User.Roles.RIDER,
            User.Roles.ADMIN,
            User.Roles.SUPERADMIN,
        }:
            raise ValidationError("Selected user is not a rider.")
        if order.status != Order.Status.DISPATCHED:
            raise ValidationError("Only dispatched orders can be handed to a rider.")
        if getattr(order, "delivery", None) and order.delivery.status != Delivery.Status.FAILED:
            raise ValidationError("This order already has an active rider.")

        delivery = getattr(order, "delivery", None)
        if delivery:
            delivery.rider = rider
            delivery.status = Delivery.Status.ASSIGNED
            delivery.picked_up_at = None
            delivery.delivered_at = None
            delivery.notes = notes[:255]
            delivery.save()
        else:
            delivery = Delivery.objects.create(order=order, rider=rider, notes=notes[:255])
        return delivery

    @classmethod
    @transaction.atomic
    def transition(cls, delivery, new_status, actor=None, notes=""):
        """Move a delivery to *new_status* with order side effects."""
        new_status = str(getattr(new_status, "value", new_status))
        allowed = set(Delivery.FLOW.get(delivery.status, set()))
        if new_status not in allowed:
            raise ValidationError(
                f"Illegal transition: {delivery.get_status_display()} -> "
                f"{Delivery.Status(new_status).label}."
            )
        if delivery.order.status not in {
            Order.Status.DISPATCHED,
            Order.Status.OUT_FOR_DELIVERY,
            Order.Status.DELIVERED,
        }:
            raise ValidationError("The linked order is no longer out for delivery.")

        delivery.status = new_status
        if new_status == Delivery.Status.PICKED_UP:
            delivery.picked_up_at = timezone.now()
        elif new_status == Delivery.Status.OUT_FOR_DELIVERY:
            OrderService.transition(delivery.order, Order.Status.OUT_FOR_DELIVERY, actor=actor)
        elif new_status == Delivery.Status.DELIVERED:
            delivery.delivered_at = timezone.now()
            if notes:
                delivery.notes = notes[:255]
            OrderService.transition(delivery.order, Order.Status.DELIVERED, actor=actor)
        elif new_status == Delivery.Status.FAILED:
            delivery.notes = (notes or delivery.notes)[:255]

        delivery.save()
        return delivery

