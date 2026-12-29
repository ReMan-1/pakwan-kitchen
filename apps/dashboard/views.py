"""Kitchen queue and management console — every action is role-guarded."""
import csv
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.accounts.decorators import KITCHEN_ROLES, MANAGEMENT_ROLES, role_required
from apps.accounts.models import User
from apps.catalog.models import Brand, Category, ContactMessage, Product, Review
from apps.inventory import services as inventory_services
from apps.inventory.models import Ingredient, StockMovement
from apps.orders.models import Delivery, DeliverySlot, Order, OrderItem, Payment, Promotion
from apps.orders.services import DeliveryService, OrderService

from .forms import (
    BrandForm,
    DateRangeForm,
    IngredientForm,
    ProductForm,
    PromotionForm,
    RestockForm,
    SlotForm,
    StaffForm,
    STAFF_ROLE_CHOICES,
)

ACTIVE_STATUSES = (
    Order.Status.NEW,
    Order.Status.ACCEPTED,
    Order.Status.PREPARING,
    Order.Status.READY,
    Order.Status.DISPATCHED,
)
CLOSED_STATUSES = (Order.Status.DELIVERED, Order.Status.CANCELLED)

ACTION_TO_STATUS = {
    "accept": "accepted",
    "prepare": "preparing",
    "ready": "ready",
    "dispatch": "dispatched",
    "out_for_delivery": "out_for_delivery",
    "deliver": "delivered",
    "cancel": "cancelled",
}

STAFF_ROLE_VALUES = ("kitchen", "admin", "superadmin")
MANAGEABLE_ROLE_VALUES = ("kitchen", "rider", "admin", "superadmin")
PAGE_SIZE = 20


# ---------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------
def _wants_json(request) -> bool:
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
    )


def _status_label(value: str) -> str:
    try:
        return Order.Status(value).label
    except ValueError:
        return value


def _payment_of(order):
    return Payment.objects.filter(order=order).first()


def _exc_message(exc: ValidationError) -> str:
    parts = getattr(exc, "messages", None) or [str(exc)]
    return "; ".join(parts)


def _paginate(queryset, request, size: int = PAGE_SIZE):
    return Paginator(queryset, size).get_page(request.GET.get("page"))


def _queue_payload(order) -> dict:
    payment = _payment_of(order)
    return {
        "id": order.pk,
        "number": order.number,
        "status": order.status,
        "status_label": order.get_status_display(),
        "priority": order.priority,
        "priority_label": order.get_priority_display(),
        "order_type": order.order_type,
        "order_type_label": order.get_order_type_display(),
        "customer": order.customer_name,
        "phone": order.phone,
        "address": order.delivery_address,
        "notes": order.notes,
        "subtotal": str(order.subtotal),
        "discount": str(order.discount_amount),
        "delivery_fee": str(order.delivery_fee),
        "total": str(order.total),
        "payment_method": payment.get_method_display() if payment else "",
        "payment_status": payment.status if payment else "",
        "slot": str(order.slot) if order.slot_id else "",
        "eta_minutes": order.eta_minutes,
        "assigned_to": order.assigned_to.get_username() if order.assigned_to_id else "",
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "name": item.product_name,
                "brand": item.brand_name,
                "qty": item.quantity,
                "options": item.options_text,
                "line_total": str(item.line_total),
            }
            for item in order.items.all()
        ],
        "next_actions": [
            {"value": value, "label": _status_label(value)}
            for value in order.next_statuses()
        ],
    }


# ===========================================================================
# KITCHEN DASHBOARD  (kitchen / admin / superadmin)
# ===========================================================================
@role_required(*KITCHEN_ROLES)
def kitchen_queue(request):
    staff = User.objects.filter(role__in=STAFF_ROLE_VALUES, is_active=True).order_by(
        "first_name", "username"
    )
    low_count = inventory_services.low_stock_ingredients().count()
    return render(
        request,
        "dashboard/queue.html",
        {"staff": staff, "low_stock": low_count},
    )


@role_required(*KITCHEN_ROLES)
@require_GET
def kitchen_queue_data(request):
    """Live queue state for the polling board."""
    active = (
        Order.objects.filter(status__in=ACTIVE_STATUSES)
        .select_related("slot", "assigned_to")
        .prefetch_related("items")
    )
    orders = sorted(active, key=lambda o: (o.priority_rank, o.created_at))
    recent = (
        Order.objects.filter(status__in=CLOSED_STATUSES)
        .select_related("slot", "assigned_to")
        .prefetch_related("items")
        .order_by("-updated_at")[:8]
    )
    return JsonResponse(
        {
            "now": timezone.now().isoformat(),
            "counts": {status: active.filter(status=status).count() for status in ACTIVE_STATUSES},
            "orders": [_queue_payload(o) for o in orders],
            "recent": [_queue_payload(o) for o in recent],
        }
    )


@role_required(*KITCHEN_ROLES)
@require_GET
def kitchen_delivery_map(request):
    """Kitchen-side map showing active deliveries and rider positions."""
    active = (
        Delivery.objects.filter(
            status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP, Delivery.Status.OUT_FOR_DELIVERY]
        )
        .select_related("order", "rider", "order__slot")
        .order_by("-assigned_at")
    )
    return render(
        request,
        "dashboard/kitchen_delivery_map.html",
        {
            "active_deliveries": active,
        },
    )


@role_required(*KITCHEN_ROLES)
@require_POST
def kitchen_order_action(request, pk):
    order = get_object_or_404(Order.objects.select_related("slot"), pk=pk)
    new_status = ACTION_TO_STATUS.get(request.POST.get("action", ""))
    if not new_status:
        message = "Unknown action."
        if _wants_json(request):
            return JsonResponse({"ok": False, "message": message}, status=400)
        messages.error(request, message)
        return redirect("kitchen_queue")
    try:
        OrderService.transition(order, new_status, actor=request.user)
        order.refresh_from_db()
        ok, message = True, f"{order.number} → {order.get_status_display()}."
    except ValidationError as exc:
        order.refresh_from_db()
        ok, message = False, _exc_message(exc)
    if _wants_json(request):
        return JsonResponse(
            {"ok": ok, "message": message, "order": _queue_payload(order)},
            status=200 if ok else 400,
        )
    (messages.success if ok else messages.error)(request, message)
    return redirect("kitchen_queue")


@role_required(*KITCHEN_ROLES)
@require_POST
def kitchen_order_assign(request, pk):
    order = get_object_or_404(Order, pk=pk)
    staff_ref = request.POST.get("staff_id", "")
    staff_user = None
    if staff_ref == "me":
        staff_user = request.user
    elif staff_ref:
        staff_user = get_object_or_404(User, pk=staff_ref)
    eta = request.POST.get("eta_minutes") or None
    priority = request.POST.get("priority") or None
    try:
        OrderService.assign(order, staff_user=staff_user, eta_minutes=eta, priority=priority)
        order.refresh_from_db()
        ok, message = True, f"{order.number} assignment updated."
    except ValidationError as exc:
        order.refresh_from_db()
        ok, message = False, _exc_message(exc)
    if _wants_json(request):
        return JsonResponse(
            {"ok": ok, "message": message, "order": _queue_payload(order)},
            status=200 if ok else 400,
        )
    (messages.success if ok else messages.error)(request, message)
    return redirect("kitchen_queue")


@role_required(*KITCHEN_ROLES)
@require_http_methods(["GET", "POST"])
def kitchen_inventory(request):
    if request.method == "POST":
        ingredient = get_object_or_404(Ingredient, pk=request.POST.get("ingredient_id"))
        action = request.POST.get("action")
        try:
            quantity = Decimal(str(request.POST.get("quantity", "0")).strip() or "0")
        except InvalidOperation:
            messages.error(request, "Enter a valid quantity.")
            return redirect("kitchen_inventory")
        try:
            if action == "restock":
                inventory_services.restock_ingredient(
                    ingredient, quantity, actor=request.user, note="kitchen restock"
                )
                messages.success(request, f"Restocked {ingredient.name}.")
            elif action == "wastage":
                inventory_services.record_wastage(ingredient, quantity, actor=request.user)
                messages.success(request, f"Wastage recorded for {ingredient.name}.")
            else:
                messages.error(request, "Unknown action.")
        except ValidationError as exc:
            messages.error(request, _exc_message(exc))
        return redirect("kitchen_inventory")

    ingredients = Ingredient.objects.filter(is_active=True).order_by("name")
    low_ids = {i.id for i in inventory_services.low_stock_ingredients()}
    movements = StockMovement.objects.select_related("ingredient", "created_by")[:40]
    return render(
        request,
        "dashboard/kitchen_inventory.html",
        {"ingredients": ingredients, "low_ids": low_ids, "movements": movements, "low_count": len(low_ids)},
    )


# ===========================================================================
# MANAGEMENT CONSOLE  (admin / superadmin)
# ===========================================================================
@role_required(*MANAGEMENT_ROLES)
def manage_overview(request):
    today = timezone.localdate()
    start = today - timedelta(days=6)
    range_start = timezone.make_aware(datetime.combine(start, time.min))
    range_end = timezone.make_aware(datetime.combine(today, time.max))
    placed = Order.objects.filter(created_at__range=(range_start, range_end))

    buckets = {}
    for offset in range(7):
        day = start + timedelta(days=offset)
        buckets[day] = {
            "date": day,
            "label": day.strftime("%a %d"),
            "revenue": Decimal("0"),
            "delivered": 0,
            "placed": 0,
            "cancelled": 0,
        }
    for order in placed:
        bucket = buckets.get(timezone.localdate(order.created_at))
        if not bucket:
            continue
        bucket["placed"] += 1
        if order.status == Order.Status.DELIVERED:
            bucket["delivered"] += 1
            bucket["revenue"] += order.total
        elif order.status == Order.Status.CANCELLED:
            bucket["cancelled"] += 1
    chart = [buckets[start + timedelta(days=offset)] for offset in range(7)]
    max_revenue = max((b["revenue"] for b in chart), default=Decimal("0")) or Decimal("1")

    kpis = {
        "revenue_today": buckets[today]["revenue"],
        "orders_today": buckets[today]["placed"],
        "active_orders": Order.objects.filter(status__in=ACTIVE_STATUSES).count(),
        "pending_payments": Payment.objects.filter(
            status=Payment.Status.PENDING, order__status__in=ACTIVE_STATUSES
        ).count(),
        "low_stock": inventory_services.low_stock_ingredients().count(),
        "customers": User.objects.filter(role=User.Roles.CUSTOMER, is_active=True).count(),
    }
    top_products = (
        OrderItem.objects.filter(
            order__status=Order.Status.DELIVERED,
            order__created_at__range=(range_start, range_end),
        )
        .values("product_name", "brand_name")
        .annotate(qty=Sum("quantity"), revenue=Sum("line_total"))
        .order_by("-revenue")[:5]
    )
    recent_orders = Order.objects.select_related("payment", "user").order_by("-created_at")[:8]
    return render(
        request,
        "dashboard/overview.html",
        {
            "kpis": kpis,
            "chart": chart,
            "max_revenue": max_revenue,
            "top_products": top_products,
            "recent_orders": recent_orders,
        },
    )


# ---- orders ---------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_orders(request):
    orders = (
        Order.objects.select_related("user", "payment")
        .annotate(item_count=Count("items"))
        .order_by("-created_at")
    )
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    if status in Order.Status.values:
        orders = orders.filter(status=status)
    if query:
        orders = orders.filter(
            Q(number__icontains=query)
            | Q(customer_name__icontains=query)
            | Q(phone__icontains=query)
            | Q(user__username__icontains=query)
        )
    page_obj = _paginate(orders, request)
    base_qs = urlencode({k: v for k, v in request.GET.items() if k != "page"})
    return render(
        request,
        "dashboard/orders.html",
        {"page_obj": page_obj, "status": status, "q": query, "base_qs": base_qs, "statuses": Order.Status.values},
    )


@role_required(*MANAGEMENT_ROLES)
def manage_order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.select_related("user", "slot", "promo", "payment"), pk=pk
    )
    steps = ["new", "accepted", "preparing", "ready", "dispatched", "delivered"]
    step_index = steps.index(order.status) if order.status in steps else None
    staff = User.objects.filter(role__in=STAFF_ROLE_VALUES, is_active=True).order_by("first_name", "username")
    return render(
        request,
        "dashboard/order_detail.html",
        {
            "order": order,
            "items": order.items.select_related("product"),
            "payment": _payment_of(order),
            "staff": staff,
            "next_actions": [{"value": s, "label": _status_label(s)} for s in order.next_statuses()],
            "steps": steps,
            "step_index": step_index,
            "movements": StockMovement.objects.filter(reference=order.number).select_related("ingredient"),
        },
    )


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_order_transition(request, pk):
    order = get_object_or_404(Order, pk=pk)
    new_status = request.POST.get("status", "")
    if new_status not in Order.Status.values:
        messages.error(request, "Unknown status.")
        return redirect("manage_order_detail", pk=pk)
    try:
        OrderService.transition(order, new_status, actor=request.user)
        order.refresh_from_db()
        messages.success(request, f"{order.number} is now {order.get_status_display()}.")
    except ValidationError as exc:
        order.refresh_from_db()
        messages.error(request, _exc_message(exc))
    return redirect("manage_order_detail", pk=order.pk)


# ---- brands ---------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_brands(request):
    brands = Brand.objects.annotate(
        dishes=Count("products"),
        live_dishes=Count("products", filter=Q(products__is_available=True)),
    )
    return render(request, "dashboard/brands.html", {"brands": brands})


@role_required(*MANAGEMENT_ROLES)
def manage_brand_create(request):
    form = BrandForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        brand = form.save()
        messages.success(request, f"Brand '{brand.name}' created.")
        return redirect("manage_brands")
    return render(request, "dashboard/brand_form.html", {"form": form, "is_new": True})


@role_required(*MANAGEMENT_ROLES)
def manage_brand_edit(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    form = BrandForm(request.POST or None, instance=brand)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Brand '{brand.name}' updated.")
        return redirect("manage_brands")
    return render(request, "dashboard/brand_form.html", {"form": form, "brand": brand, "is_new": False})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_brand_toggle(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    brand.is_active = not brand.is_active
    brand.save(update_fields=["is_active"])
    messages.success(request, f"Brand '{brand.name}' is now {'live' if brand.is_active else 'hidden'}.")
    return redirect("manage_brands")


# ---- products -------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_products(request):
    products = Product.objects.select_related("brand", "category").order_by("brand__sort_order", "category__sort_order", "name")
    brand_id = request.GET.get("brand", "")
    query = request.GET.get("q", "").strip()
    availability = request.GET.get("availability", "")
    if brand_id.isdigit():
        products = products.filter(brand_id=brand_id)
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if availability == "available":
        products = products.filter(is_available=True)
    elif availability == "sold_out":
        products = products.filter(is_available=False)
    page_obj = _paginate(products, request)
    base_qs = urlencode({k: v for k, v in request.GET.items() if k != "page"})
    return render(
        request,
        "dashboard/products.html",
        {
            "page_obj": page_obj,
            "brands": Brand.objects.all(),
            "brand_id": brand_id,
            "q": query,
            "availability": availability,
            "base_qs": base_qs,
        },
    )


@role_required(*MANAGEMENT_ROLES)
def manage_product_create(request):
    form = ProductForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        product = form.save()
        messages.success(request, f"'{product.name}' created.")
        return redirect("manage_products")
    return render(request, "dashboard/product_form.html", {"form": form, "is_new": True})


@role_required(*MANAGEMENT_ROLES)
def manage_product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"'{product.name}' updated.")
        return redirect("manage_products")
    return render(request, "dashboard/product_form.html", {"form": form, "product": product, "is_new": False})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_available = not product.is_available
    product.save(update_fields=["is_available"])
    messages.success(request, f"'{product.name}' is now {'available' if product.is_available else 'sold out'}.")
    return redirect("manage_products")


# ---- promotions -----------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_promotions(request):
    promotions = Promotion.objects.order_by("-is_active", "code")
    return render(request, "dashboard/promotions.html", {"promotions": promotions})


@role_required(*MANAGEMENT_ROLES)
def manage_promotion_create(request):
    form = PromotionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        promo = form.save()
        messages.success(request, f"Promo '{promo.code}' created.")
        return redirect("manage_promotions")
    return render(request, "dashboard/promotion_form.html", {"form": form, "is_new": True})


@role_required(*MANAGEMENT_ROLES)
def manage_promotion_edit(request, pk):
    promo = get_object_or_404(Promotion, pk=pk)
    form = PromotionForm(request.POST or None, instance=promo)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Promo '{promo.code}' updated.")
        return redirect("manage_promotions")
    return render(request, "dashboard/promotion_form.html", {"form": form, "promo": promo, "is_new": False})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_promotion_toggle(request, pk):
    promo = get_object_or_404(Promotion, pk=pk)
    promo.is_active = not promo.is_active
    promo.save(update_fields=["is_active"])
    messages.success(request, f"Promo '{promo.code}' is now {'active' if promo.is_active else 'paused'}.")
    return redirect("manage_promotions")


# ---- inventory ------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
@require_http_methods(["GET", "POST"])
def manage_inventory(request):
    edit_ref = request.POST.get("pk") or request.GET.get("edit") or ""
    instance = Ingredient.objects.filter(pk=edit_ref).first() if str(edit_ref).isdigit() else None

    if request.method == "POST":
        action = request.POST.get("action", "save")
        if action in ("restock", "wastage"):
            ingredient = get_object_or_404(Ingredient, pk=request.POST.get("ingredient_id"))
            try:
                quantity = Decimal(str(request.POST.get("quantity", "0")).strip() or "0")
            except InvalidOperation:
                messages.error(request, "Enter a valid quantity.")
                return redirect("manage_inventory")
            try:
                if action == "restock":
                    restock_form = RestockForm({"quantity": str(quantity)})
                    if restock_form.is_valid():
                        inventory_services.restock_ingredient(
                            ingredient,
                            restock_form.cleaned_data["quantity"],
                            actor=request.user,
                            note="console restock",
                        )
                        messages.success(request, f"Restocked {ingredient.name}.")
                    else:
                        messages.error(
                            request,
                            "; ".join(restock_form.errors.get("quantity", ["Invalid quantity."])),
                        )
                else:
                    inventory_services.record_wastage(ingredient, quantity, actor=request.user)
                    messages.success(request, f"Wastage recorded for {ingredient.name}.")
            except ValidationError as exc:
                messages.error(request, _exc_message(exc))
            return redirect("manage_inventory")

        form = IngredientForm(request.POST, instance=instance)
        if form.is_valid():
            ingredient = form.save()
            messages.success(request, f"Ingredient '{ingredient.name}' saved.")
            return redirect("manage_inventory")
    else:
        form = IngredientForm(instance=instance)

    ingredients = Ingredient.objects.order_by("name")
    low_ids = {i.id for i in inventory_services.low_stock_ingredients()}
    movements = StockMovement.objects.select_related("ingredient", "created_by")[:30]
    return render(
        request,
        "dashboard/inventory.html",
        {
            "form": form,
            "editing": instance,
            "ingredients": ingredients,
            "low_ids": low_ids,
            "movements": movements,
        },
    )


# ---- delivery slots -------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_slots(request):
    today = timezone.localdate()
    if request.method == "POST":
        form = SlotForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Delivery slot created.")
            return redirect("manage_slots")
    else:
        form = SlotForm(initial={"date": today + timedelta(days=1), "capacity": 20})
    slots = (
        DeliverySlot.objects.filter(date__gte=today - timedelta(days=3))
        .annotate(booked=Count("orders", filter=~Q(orders__status=Order.Status.CANCELLED)))
        .order_by("date", "start_time")
    )
    return render(request, "dashboard/slots.html", {"form": form, "slots": slots})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_slot_toggle(request, pk):
    slot = get_object_or_404(DeliverySlot, pk=pk)
    slot.is_active = not slot.is_active
    slot.save(update_fields=["is_active"])
    messages.success(request, f"Slot {slot} is now {'bookable' if slot.is_active else 'closed'}.")
    return redirect("manage_slots")


# ---- customers ------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_customers(request):
    customers = (
        User.objects.filter(role=User.Roles.CUSTOMER)
        .annotate(order_count=Count("orders", distinct=True), lifetime=Sum("orders__total"))
        .order_by("-date_joined")
    )
    query = request.GET.get("q", "").strip()
    if query:
        customers = customers.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
        )
    page_obj = _paginate(customers, request)
    base_qs = urlencode({k: v for k, v in request.GET.items() if k != "page"})
    return render(request, "dashboard/customers.html", {"page_obj": page_obj, "q": query, "base_qs": base_qs})


# ---- staff ----------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_staff(request):
    staff = (
        User.objects.filter(role__in=MANAGEABLE_ROLE_VALUES)
        .annotate(assigned=Count("assigned_orders"))
        .order_by("role", "username")
    )
    form = StaffForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Staff account '{user.username}' created.")
        return redirect("manage_staff")
    return render(request, "dashboard/staff.html", {"staff": staff, "form": form, "roles": STAFF_ROLE_CHOICES})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_staff_role(request, pk):
    target = get_object_or_404(User, pk=pk)
    new_role = request.POST.get("role", "")
    if target.role not in MANAGEABLE_ROLE_VALUES or new_role not in MANAGEABLE_ROLE_VALUES:
        messages.error(request, "Unknown role or user.")
        return redirect("manage_staff")
    if target == request.user:
        messages.error(request, "You cannot change your own role.")
        return redirect("manage_staff")
    if (new_role == "superadmin" or target.role == "superadmin") and not request.user.is_superadmin:
        messages.error(request, "Only a Super Administrator can manage Super Administrator accounts.")
        return redirect("manage_staff")
    target.role = new_role
    target.save(update_fields=["role"])
    messages.success(request, f"{target.username} is now a {target.get_role_display()}.")
    return redirect("manage_staff")


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_staff_toggle(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target == request.user:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect("manage_staff")
    if target.role == "superadmin" and not request.user.is_superadmin:
        messages.error(request, "Only a Super Administrator can manage Super Administrator accounts.")
        return redirect("manage_staff")
    target.is_active = not target.is_active
    target.save(update_fields=["is_active"])
    messages.success(request, f"{target.username} is now {'active' if target.is_active else 'inactive'}.")
    return redirect("manage_staff")


# ---- reviews --------------------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_reviews(request):
    reviews = Review.objects.select_related("product", "user").order_by("-created_at")
    state = request.GET.get("state", "")
    if state == "approved":
        reviews = reviews.filter(is_approved=True)
    elif state == "pending":
        reviews = reviews.filter(is_approved=False)
    page_obj = _paginate(reviews, request)
    base_qs = urlencode({k: v for k, v in request.GET.items() if k != "page"})
    return render(request, "dashboard/reviews.html", {"page_obj": page_obj, "state": state, "base_qs": base_qs})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_review_toggle(request, pk):
    review = get_object_or_404(Review, pk=pk)
    review.is_approved = not review.is_approved
    review.save(update_fields=["is_approved"])
    messages.success(request, "Review approved." if review.is_approved else "Review hidden.")
    return redirect("manage_reviews")


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_review_delete(request, pk):
    review = get_object_or_404(Review.objects.select_related("product"), pk=pk)
    name = str(review.product)
    review.delete()
    messages.success(request, f"Deleted the review for {name}.")
    return redirect("manage_reviews")


# ---- contact messages -----------------------------------------------------
@role_required(*MANAGEMENT_ROLES)
def manage_messages(request):
    enquiries = ContactMessage.objects.order_by("-created_at")
    page_obj = _paginate(enquiries, request)
    return render(request, "dashboard/messages.html", {"page_obj": page_obj})


@role_required(*MANAGEMENT_ROLES)
@require_POST
def manage_message_toggle(request, pk):
    enquiry = get_object_or_404(ContactMessage, pk=pk)
    enquiry.is_handled = not enquiry.is_handled
    enquiry.save(update_fields=["is_handled"])
    messages.success(request, "Marked as handled." if enquiry.is_handled else "Reopened.")
    return redirect("manage_messages")


# ---- sales report ---------------------------------------------------------
def _report_data(date_from, date_to) -> dict:
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    range_start = timezone.make_aware(datetime.combine(date_from, time.min))
    range_end = timezone.make_aware(datetime.combine(date_to, time.max))
    placed = Order.objects.filter(created_at__range=(range_start, range_end))
    delivered = placed.filter(status=Order.Status.DELIVERED)
    delivered_count = delivered.count()

    by_day = {}
    day = date_from
    while day <= date_to:
        by_day[day] = {"date": day, "placed": 0, "delivered": 0, "cancelled": 0, "revenue": Decimal("0")}
        day += timedelta(days=1)
    for order in placed:
        entry = by_day.get(timezone.localdate(order.created_at))
        if not entry:
            continue
        entry["placed"] += 1
        if order.status == Order.Status.DELIVERED:
            entry["delivered"] += 1
            entry["revenue"] += order.total
        elif order.status == Order.Status.CANCELLED:
            entry["cancelled"] += 1

    items = OrderItem.objects.filter(order__in=delivered)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "placed": placed.count(),
        "delivered": delivered_count,
        "cancelled": placed.filter(status=Order.Status.CANCELLED).count(),
        "revenue": delivered.aggregate(total=Sum("total"))["total"] or Decimal("0"),
        "avg_order": (delivered.aggregate(total=Sum("total"))["total"] or Decimal("0")) / delivered_count if delivered_count else Decimal("0"),
        "days": list(by_day.values()),
        "by_brand": items.values("product__brand__name").annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue"),
        "by_category": items.values("product__category__name").annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue"),
        "by_method": (
            Payment.objects.filter(order__in=delivered, status=Payment.Status.PAID)
            .values("method")
            .annotate(collected=Sum("amount"), count=Count("id"))
            .order_by("-collected")
        ),
    }


def _report_range(request):
    today = timezone.localdate()
    form = DateRangeForm(request.GET or None)
    if form.is_valid():
        return form, _report_data(form.cleaned_data["date_from"], form.cleaned_data["date_to"])
    return form, _report_data(today - timedelta(days=6), today)


@role_required(*MANAGEMENT_ROLES)
def manage_report(request):
    form, data = _report_range(request)
    params = urlencode({"date_from": data["date_from"].isoformat(), "date_to": data["date_to"].isoformat()})
    csv_url = f"{reverse('manage_report_csv')}?{params}"
    return render(request, "dashboard/report.html", {"form": form, "data": data, "csv_url": csv_url})


@role_required(*MANAGEMENT_ROLES)
def manage_report_csv(request):
    _, data = _report_range(request)
    response = HttpResponse(content_type="text/csv")
    filename = f"pakwan-sales-{data['date_from']:%Y%m%d}-{data['date_to']:%Y%m%d}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(["Pakwan sales report", f"{data['date_from']} to {data['date_to']}"])
    writer.writerow([])
    writer.writerow(["Date", "Orders placed", "Delivered", "Cancelled", "Revenue (NPR)"])
    for row in data["days"]:
        writer.writerow([row["date"], row["placed"], row["delivered"], row["cancelled"], f"{row['revenue']:.2f}"])
    writer.writerow([])
    writer.writerow(["Total revenue (NPR)", f"{data['revenue']:.2f}"])
    writer.writerow(["Delivered orders", data["delivered"]])
    writer.writerow(["Cancelled orders", data["cancelled"]])
    writer.writerow(["Average order value (NPR)", f"{data['avg_order']:.2f}"])
    writer.writerow([])
    writer.writerow(["By brand", "Qty sold", "Revenue (NPR)"])
    for row in data["by_brand"]:
        writer.writerow([row["product__brand__name"] or "-", row["qty"], f"{row['revenue']:.2f}"])
    return response


# ===========================================================================
# RIDER DASHBOARD  (rider / admin / superadmin)
# ===========================================================================
RIDER_ROLES = ("rider", "admin", "superadmin")

DELIVERY_ACTIONS = {
    "pick_up": Delivery.Status.PICKED_UP,
    "out_for_delivery": Delivery.Status.OUT_FOR_DELIVERY,
    "deliver": Delivery.Status.DELIVERED,
    "fail": Delivery.Status.FAILED,
}


@role_required(*RIDER_ROLES)
def rider_home(request):
    """Rider board: my active runs first, then today's completed history."""
    mine = Delivery.objects.filter(rider=request.user).select_related(
        "order", "order__slot", "order__payment"
    )
    active = mine.filter(status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP])
    history = mine.exclude(status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP])[:20]
    return render(
        request,
        "dashboard/rider.html",
        {"active_deliveries": active, "history": history},
    )


@role_required(*RIDER_ROLES)
@require_POST
def rider_action(request, pk):
    """Rider advances one of their own deliveries (never someone else's)."""
    delivery = get_object_or_404(
        Delivery.objects.select_related("order", "order__payment"), pk=pk
    )
    if delivery.rider_id != request.user.pk and not request.user.is_management:
        raise PermissionDenied("This run is not assigned to you.")
    new_status = DELIVERY_ACTIONS.get(request.POST.get("action", ""))
    notes = (request.POST.get("notes") or "").strip()
    if not new_status:
        messages.error(request, "Unknown action.")
        return redirect("rider_home")
    try:
        DeliveryService.transition(delivery, new_status, actor=request.user, notes=notes)
        delivery.refresh_from_db()
        ok, message = True, f"{delivery.order.number} → {delivery.get_status_display()}."
    except ValidationError as exc:
        delivery.refresh_from_db()
        ok, message = False, _exc_message(exc)
    (messages.success if ok else messages.error)(request, message)
    return redirect("rider_home")


@role_required(*RIDER_ROLES)
@require_POST
def rider_position(request):
    """Rider console reports live GPS: stores it on the active delivery run.

    Body: JSON {lat, lon}. Only the rider's own active run (ASSIGNED or
    PICKED_UP) is updated — PICKED_UP wins when both exist, since that run is
    in transit. Positions are never simulated anywhere in the platform.
    """
    import json as _json

    try:
        payload = _json.loads(request.body.decode("utf-8") or "{}")
    except (_json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "message": "Invalid request body."}, status=400)
    try:
        lat = float(payload.get("lat"))
        lon = float(payload.get("lon"))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "message": "lat and lon are required numbers."}, status=400)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return JsonResponse({"ok": False, "message": "Coordinates out of range."}, status=400)

    mine = Delivery.objects.filter(rider=request.user).select_related("order")
    active = list(mine.filter(status=Delivery.Status.PICKED_UP)) or list(
        mine.filter(status=Delivery.Status.ASSIGNED)
    )
    if not active:
        return JsonResponse(
            {"ok": False, "message": "No active delivery run to attach the location to."},
            status=404,
        )
    delivery = active[0]
    delivery.rider_lat = round(lat, 6)
    delivery.rider_lon = round(lon, 6)
    delivery.rider_reported_at = timezone.now()
    delivery.save(update_fields=["rider_lat", "rider_lon", "rider_reported_at"])
    return JsonResponse(
        {
            "ok": True,
            "number": delivery.order.number,
            "lat": delivery.rider_lat,
            "lon": delivery.rider_lon,
            "delivery_status": delivery.status,
        }
    )


# ===========================================================================
# DISPATCH BOARD  (admin / superadmin)
# ===========================================================================
@role_required(*MANAGEMENT_ROLES)
def dispatch_board(request):
    """Assign riders to dispatched orders and watch active runs."""
    riders = User.objects.filter(role=User.Roles.RIDER, is_active=True).order_by(
        "first_name", "username"
    )
    return render(
        request,
        "dashboard/dispatch.html",
        {
            "unassigned": DeliveryService.unassigned_orders(),
            "active_deliveries": DeliveryService.active_deliveries(),
            "riders": riders,
            "recent": Delivery.objects.exclude(
                status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP]
            )
            .select_related("order", "rider")[:12],
        },
    )


@role_required(*MANAGEMENT_ROLES)
@require_GET
def dispatch_positions(request):
    """Live rider positions for the dispatch board map (management only).

    Reads the same Delivery fields the rider console reports to. Riders that
    have not shared a position appear with null lat/lon — the map only draws
    dots for real reports.
    """
    from apps.orders.geo import KITCHEN_LAT, KITCHEN_LON

    active = (
        Delivery.objects.filter(
            status__in=[Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP]
        )
        .select_related("order", "rider")
        .order_by("assigned_at")
    )
    riders = []
    for delivery in active:
        riders.append(
            {
                "delivery_id": delivery.pk,
                "number": delivery.order.number,
                "rider": delivery.rider.get_full_name() or delivery.rider.username,
                "status": delivery.status,
                "status_label": delivery.get_status_display(),
                "lat": delivery.rider_lat,
                "lon": delivery.rider_lon,
                "reported_at": delivery.rider_reported_at.isoformat()
                if delivery.rider_reported_at
                else "",
                "destination_lat": delivery.order.delivery_lat,
                "destination_lon": delivery.order.delivery_lon,
            }
        )
    return JsonResponse(
        {
            "kitchen": {"lat": KITCHEN_LAT, "lon": KITCHEN_LON},
            "active": len(riders),
            "reporting": sum(1 for r in riders if r["lat"] is not None),
            "riders": riders,
        }
    )


@role_required(*MANAGEMENT_ROLES)
@require_POST
def dispatch_assign(request, pk):
    order = get_object_or_404(Order, pk=pk)
    rider_ref = request.POST.get("rider_id", "")
    rider = User.objects.filter(pk=rider_ref).first() if rider_ref else None
    try:
        DeliveryService.assign(order, rider, notes=(request.POST.get("notes") or "").strip())
        ok, message = True, f"Rider assigned to {order.number}."
    except ValidationError as exc:
        ok, message = False, _exc_message(exc)
    (messages.success if ok else messages.error)(request, message)
    return redirect("dispatch_board")
