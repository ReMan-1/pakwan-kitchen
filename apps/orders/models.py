"""Order models: carts, orders, items, payments, promotions, delivery slots."""
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Order(models.Model):
    """A customer order. One order can span brands (centralised kitchen)."""

    class Status(models.TextChoices):
        NEW = "new", "New"
        ACCEPTED = "accepted", "Accepted"
        PREPARING = "preparing", "Preparing"
        READY = "ready", "Ready"
        DISPATCHED = "dispatched", "Dispatched"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    class OrderType(models.TextChoices):
        DELIVERY = "delivery", "Delivery"
        PICKUP = "pickup", "Pickup"

    # Legal status moves — enforced by orders.services.OrderService.transition.
    # Keys/values are plain strings so lookups never depend on enum hashing.
    FLOW = {
        "new": {"accepted", "cancelled"},
        "accepted": {"preparing", "cancelled"},
        "preparing": {"ready", "cancelled"},
        "ready": {"dispatched", "cancelled"},
        "dispatched": {"out_for_delivery", "cancelled"},
        "out_for_delivery": {"delivered", "cancelled"},
        "delivered": set(),
        "cancelled": set(),
    }

    PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2}

    number = models.CharField("order number", max_length=16, unique=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.NORMAL)
    order_type = models.CharField(max_length=10, choices=OrderType.choices, default=OrderType.DELIVERY)

    customer_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15)
    delivery_address = models.CharField(max_length=255, blank=True)
    # Geocoded delivery coordinates (Nominatim, cached on first tracking view).
    delivery_lat = models.FloatField(null=True, blank=True)
    delivery_lon = models.FloatField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    promo = models.ForeignKey("Promotion", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    # Snapshot of the code actually applied, kept for audit even if the
    # promotion row is later deleted (the FK above becomes NULL).
    promo_code = models.CharField("promo code snapshot", max_length=24, blank=True)
    slot = models.ForeignKey("DeliverySlot", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_orders",
        limit_choices_to={"role__in": ["kitchen", "admin", "superadmin"]},
    )
    eta_minutes = models.PositiveSmallIntegerField(null=True, blank=True)

    inventory_consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.number} — {self.customer_name} ({self.get_status_display()})"

    # ---- helpers ----------------------------------------------------------
    @property
    def is_active(self) -> bool:
        return self.status not in (self.Status.DELIVERED, self.Status.CANCELLED)

    @property
    def priority_rank(self) -> int:
        return self.PRIORITY_ORDER.get(self.priority, 2)

    def next_statuses(self):
        """Plain-string status values this order may legally move to."""
        return sorted(Order.FLOW.get(self.status, set()))


class OrderItem(models.Model):
    """Immutable snapshot of a purchased product (name/price at purchase time)."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="order_items")
    product_name = models.CharField(max_length=120)
    brand_name = models.CharField(max_length=80)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    options_text = models.CharField(max_length=255, blank=True)
    line_total = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.quantity} × {self.product_name} ({self.order.number})"


class Payment(models.Model):
    """Payment record — created at order placement, never faked.

    COD stays PENDING until the order is DELIVERED. Online methods are only
    marked PAID after the gateway signature/lookup verification succeeds.
    """

    class Method(models.TextChoices):
        COD = "cod", "Cash on Delivery"
        ESEWA = "esewa", "eSewa"
        KHALTI = "khalti", "Khalti"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="payment")
    method = models.CharField(max_length=10, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    provider_ref = models.CharField("provider reference", max_length=128, blank=True)
    transaction_id = models.CharField(max_length=128, blank=True)
    payload = models.JSONField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.get_method_display()} — {self.status} — Rs. {self.amount}"


class Promotion(models.Model):
    """Discount codes usable at cart/checkout."""

    class DiscountType(models.TextChoices):
        PERCENT = "percent", "Percentage"
        FIXED = "fixed", "Fixed amount"

    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    discount_type = models.CharField(max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENT)
    discount_value = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    min_subtotal = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    max_discount = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    free_delivery = models.BooleanField(default=False)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Blank = unlimited")
    times_used = models.PositiveIntegerField(default=0)
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} ({self.get_discount_type_display()})"

    def is_live(self, today=None) -> bool:
        today = today or timezone.localdate()
        if not self.is_active:
            return False
        if self.valid_from and today < self.valid_from:
            return False
        if self.valid_to and today > self.valid_to:
            return False
        if self.usage_limit is not None and self.times_used >= self.usage_limit:
            return False
        return True


class DeliverySlot(models.Model):
    """A bookable delivery window. Capacity limits orders per slot."""
    date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    capacity = models.PositiveSmallIntegerField(default=20)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=("date", "start_time"), name="uniq_slot_per_day")
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.start_time:%H:%M}–{self.end_time:%H:%M}"

    def booked_count(self) -> int:
        return self.orders.exclude(status__in=[Order.Status.CANCELLED]).count()

    @property
    def remaining(self) -> int:
        return max(self.capacity - self.booked_count(), 0)

    @property
    def is_bookable(self) -> bool:
        return self.is_active and self.remaining > 0


class Delivery(models.Model):
    """Rider assignment for a dispatched order (one active hand-off per order).

    Kitchen dispatches the order (Order.Status.DISPATCHED); management assigns
    a rider, the rider walks ASSIGNED -> PICKED_UP -> DELIVERED (or FAILED,
    after which management may reassign). Marking DELIVERED moves the order to
    Order.Status.DELIVERED and settles COD payments — the same side effects as
    OrderService.transition, so nothing can bypass the ledger.
    """

    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        PICKED_UP = "picked_up", "Picked up"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"

    FLOW = {
        Status.ASSIGNED: {Status.PICKED_UP, Status.FAILED},
        Status.PICKED_UP: {Status.OUT_FOR_DELIVERY, Status.FAILED},
        Status.OUT_FOR_DELIVERY: {Status.DELIVERED, Status.FAILED},
        Status.DELIVERED: set(),
        Status.FAILED: set(),
    }

    order = models.OneToOneField(
        Order, on_delete=models.CASCADE, related_name="delivery"
    )
    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deliveries",
        limit_choices_to={"role__in": ["rider", "admin", "superadmin"]},
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ASSIGNED, db_index=True)
    notes = models.CharField(max_length=255, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    # Rider's live GPS position, reported from their delivery console
    # (browser geolocation). Never simulated — the customer map only shows a
    # rider dot while these fields are populated and the run is active.
    rider_lat = models.FloatField("rider latitude", null=True, blank=True)
    rider_lon = models.FloatField("rider longitude", null=True, blank=True)
    rider_reported_at = models.DateTimeField("rider position at", null=True, blank=True)

    class Meta:
        ordering = ["-assigned_at"]

    def __str__(self) -> str:
        return f"{self.order.number} · {self.rider} · {self.get_status_display()}"


class Cart(models.Model):
    """Persistent cart for logged-in customers (guests use the session)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Cart of {self.user}"


class CartItem(models.Model):
    """A cart line: product + chosen options + quantity."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="cart_items")
    quantity = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    options = models.ManyToManyField("catalog.Option", blank=True, related_name="cart_items")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.quantity} × {self.product.name}"

    # ---- computed pricing (never trusted from the client) -------------------
    def option_list(self):
        return list(self.options.select_related("group").order_by("group__name", "name"))

    def unit_price(self) -> Decimal:
        return self.product.price + sum(o.price_delta for o in self.option_list())

    def line_total(self) -> Decimal:
        return self.unit_price() * self.quantity

    def options_label(self) -> str:
        return ", ".join(o.name for o in self.option_list())


class Wishlist(models.Model):
    """Customer wishlist — saved dishes for later."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "wishlist"
        verbose_name_plural = "wishlists"

    def __str__(self) -> str:
        return f"Wishlist of {self.user}"


class WishlistItem(models.Model):
    """One dish in a customer's wishlist."""

    wishlist = models.ForeignKey(Wishlist, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="wishlist_items")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=("wishlist", "product"), name="uniq_wishlist_item")
        ]

    def __str__(self) -> str:
        return f"{self.product.name} in {self.wishlist.user}'s wishlist"
