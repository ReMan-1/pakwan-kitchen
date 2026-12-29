"""Customer order views: cart, promo, checkout, tracking, payment gateways."""
import json
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import payments
from .forms import CheckoutForm
from .geo import KITCHEN_LAT, KITCHEN_LON, geocode_address
from apps.accounts.models import CustomerAddress
from apps.catalog.models import Product, Review
from .models import Delivery, Order, Payment, Wishlist, WishlistItem
from .services import CartService, OrderService, PromoService, SESSION_PROMO_KEY, SlotService


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _wants_json(request) -> bool:
    accept = request.headers.get("Accept", "")
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in accept


def _summary_payload(request, order_type="delivery"):
    totals = CartService.totals(request, order_type=order_type)
    promo = totals["promo"]
    remaining, percent, unlocked = _free_delivery_progress(totals)
    return {
        "count": totals["count"],
        "subtotal": f"{totals['subtotal']:.2f}",
        "discount": f"{totals['discount']:.2f}",
        "delivery_fee": f"{totals['delivery_fee']:.2f}",
        "total": f"{totals['total']:.2f}",
        "promo_code": totals["promo_code"],
        "promo_name": promo.name if promo else "",
        "free_delivery": bool(promo and promo.free_delivery),
        "free_delivery_remaining": f"{remaining:.0f}",
        "free_delivery_percent": percent,
        "free_delivery_unlocked": unlocked,
    }


def _free_delivery_progress(totals):
    """(remaining Rs, fill percent, unlocked) for the free-delivery meter."""
    promo = totals.get("promo")
    threshold = Decimal(str(getattr(settings, "FREE_DELIVERY_ABOVE", 1500)))
    subtotal = totals.get("subtotal") or Decimal("0")
    unlocked = bool((promo and promo.free_delivery) or subtotal >= threshold)
    remaining = Decimal("0") if unlocked else max(threshold - subtotal, Decimal("0"))
    percent = 100 if unlocked else (min(int(subtotal / threshold * 100), 100) if threshold else 0)
    return remaining, percent, unlocked


def _get_order_for(number, user):
    """Order visibility: the owner, or any staff member."""
    order = Order.objects.select_related("user", "slot", "promo", "payment", "delivery", "delivery__rider").filter(
        number=number
    ).first()
    if not order:
        raise Http404("Order not found.")
    if order.user_id != getattr(user, "pk", None) and not getattr(user, "is_kitchen_staff", False):
        raise PermissionDenied("You cannot view this order.")
    return order


# ---------------------------------------------------------------------------
# cart
# ---------------------------------------------------------------------------
@require_GET
def cart_view(request):
    totals = CartService.totals(request)
    fd_remaining, fd_percent, fd_unlocked = _free_delivery_progress(totals)
    return render(
        request,
        "orders/cart.html",
        {
            "totals": totals,
            "promo_code": totals["promo_code"],
            "fd_remaining": fd_remaining,
            "fd_percent": fd_percent,
            "fd_unlocked": fd_unlocked,
        },
    )


@require_POST
def cart_add_view(request):
    try:
        product = Product.objects.select_related("brand").get(pk=int(request.POST.get("product_id", 0)))
    except (ValueError, Product.DoesNotExist):
        message = "That dish could not be found."
        if _wants_json(request):
            return HttpResponse(json.dumps({"ok": False, "message": message}), content_type="application/json", status=400)
        messages.error(request, message)
        return redirect("catalog:menu")

    option_ids = request.POST.getlist("option_ids") or request.POST.getlist("option_ids[]")
    # Menu cards post one input per option group (name="opt_g<group_id>").
    if not option_ids:
        option_ids = [value for key, value in request.POST.items() if key.startswith("opt_g")]
    try:
        qty = int(request.POST.get("qty", 1))
    except ValueError:
        qty = 1

    ok, message = CartService.add(request, product, option_ids, qty)
    if _wants_json(request):
        payload = {"ok": ok, "message": message}
        payload.update(_summary_payload(request))
        return HttpResponse(
            json.dumps(payload),
            content_type="application/json",
            status=200 if ok else 400,
        )
    (messages.success if ok else messages.error)(request, message)
    return redirect("orders:cart")



@require_POST
def cart_update_view(request):
    ref = request.POST.get("ref", "")
    try:
        qty = int(request.POST.get("qty", 1))
    except ValueError:
        qty = 1
    ok, message = CartService.update(request, ref, qty)
    if _wants_json(request):
        payload = {"ok": ok, "message": message}
        payload.update(_summary_payload(request))
        lines = [
            {
                "ref": line["ref"],
                "name": line["product"].name,
                "brand": line["product"].brand.name,
                "options": line["options_label"],
                "qty": line["qty"],
                "unit_price": f"{line['unit_price']:.2f}",
                "line_total": f"{line['line_total']:.2f}",
                "image": line["product"].image_url,
                "is_veg": line["product"].is_veg,
                "is_available": line["is_available"],
            }
            for line in CartService.lines(request)
        ]
        payload["lines"] = lines
        return HttpResponse(
            json.dumps(payload), content_type="application/json", status=200 if ok else 400
        )
    (messages.success if ok else messages.error)(request, message)
    return redirect("orders:cart")

@require_POST
def cart_remove_view(request):
    ok, message = CartService.remove(request, request.POST.get("ref", ""))
    if _wants_json(request):
        payload = {"ok": ok, "message": message}
        payload.update(_summary_payload(request))
        return HttpResponse(json.dumps(payload), content_type="application/json", status=200 if ok else 400)
    (messages.success if ok else messages.error)(request, message)
    return redirect("orders:cart")


@require_POST
def cart_clear_view(request):
    CartService.clear(request)
    if _wants_json(request):
        payload = {"ok": True, "message": "Cart cleared."}
        payload.update(_summary_payload(request))
        return HttpResponse(json.dumps(payload), content_type="application/json")
    messages.info(request, "Cart cleared.")
    return redirect("orders:cart")


@require_POST
def promo_apply_view(request):
    code = request.POST.get("code", "")
    promo, discount, error = PromoService.validate(code, CartService.subtotal(request))
    if error:
        if SESSION_PROMO_KEY in request.session:
            del request.session[SESSION_PROMO_KEY]
            request.session.modified = True
        if _wants_json(request):
            return HttpResponse(json.dumps({"ok": False, "message": error}), content_type="application/json", status=400)
        messages.error(request, error)
        return redirect("orders:cart")

    request.session[SESSION_PROMO_KEY] = promo.code
    request.session.modified = True
    message = f"Promo '{promo.code}' applied — you save Rs. {discount:g}." + (
        " Free delivery included." if promo.free_delivery else ""
    )
    if _wants_json(request):
        payload = {"ok": True, "message": message}
        payload.update(_summary_payload(request))
        return HttpResponse(json.dumps(payload), content_type="application/json")
    messages.success(request, message)
    return redirect("orders:cart")


@require_POST
def promo_clear_view(request):
    if SESSION_PROMO_KEY in request.session:
        del request.session[SESSION_PROMO_KEY]
        request.session.modified = True
    if _wants_json(request):
        payload = {"ok": True, "message": "Promo removed."}
        payload.update(_summary_payload(request))
        return HttpResponse(json.dumps(payload), content_type="application/json")
    messages.info(request, "Promo removed.")
    return redirect("orders:cart")


# ---------------------------------------------------------------------------
# checkout
# ---------------------------------------------------------------------------
@login_required
def checkout_view(request):
    slots = SlotService.bookable_slots()
    addresses = CustomerAddress.objects.filter(user=request.user).order_by("-is_default", "-created_at")
    initial = {
        "customer_name": request.user.get_full_name() or request.user.username,
        "phone": request.user.phone,
        "delivery_address": request.user.address,
        "order_type": Order.OrderType.DELIVERY,
        "payment_method": Payment.Method.COD,
    }
    form = CheckoutForm(request.POST or None, slot_queryset=slots, initial=None if request.method == "POST" else initial)

    if request.method == "POST" and form.is_valid():
        cleaned = form.cleaned_data
        try:
            items, _lines = CartService.snapshot(request, strict=True)
            promo_code = request.session.get(SESSION_PROMO_KEY, "")
            order, payment = OrderService.place_order(
                user=request.user, items=items, promo_code=promo_code, cleaned=cleaned
            )
        except ValidationError as exc:
            form.add_error(None, "; ".join(exc.messages))
        else:
            # clear promo from the session — it has been consumed by the order
            if SESSION_PROMO_KEY in request.session:
                del request.session[SESSION_PROMO_KEY]
                request.session.modified = True

            if payment.method == Payment.Method.COD:
                return redirect("orders:checkout_success", number=order.number)
            if payment.method == Payment.Method.ESEWA:
                return redirect("orders:demo_payment", number=order.number)
            if payment.method == Payment.Method.KHALTI:
                return redirect("orders:khalti_initiate", number=order.number)

    totals = CartService.totals(request, order_type=request.POST.get("order_type", "delivery"))
    return render(
        request,
        "orders/checkout.html",
        {
            "form": form,
            "totals": totals,
            "slots": slots,
            "addresses": addresses,
            "esewa_ready": payments.esewa_configured(),
            "khalti_ready": payments.khalti_configured(),
        },
    )


@login_required
def checkout_success_view(request, number):
    order = _get_order_for(number, request.user)
    points_earned = int(order.total // 100)
    return render(
        request,
        "orders/order_success.html",
        {
            "order": order,
            "points_earned": points_earned,
            "current_points": request.user.loyalty_points,
        },
    )


@require_GET
@login_required
def slots_json_view(request):
    slots = [
        {
            "id": slot.pk,
            "date": slot.date.isoformat(),
            "start": slot.start_time.strftime("%H:%M"),
            "end": slot.end_time.strftime("%H:%M"),
            "label": f"{slot.date.strftime('%a %d %b')} · {slot.start_time:%H:%M}–{slot.end_time:%H:%M}",
            "remaining": slot.remaining,
        }
        for slot in SlotService.bookable_slots()
    ]
    return HttpResponse(json.dumps({"slots": slots}), content_type="application/json")


# ---------------------------------------------------------------------------
# my orders / tracking
# ---------------------------------------------------------------------------
@login_required
def my_orders_view(request):
    orders = Order.objects.filter(user=request.user).select_related("payment", "slot").order_by("-created_at")
    return render(request, "orders/my_orders.html", {"orders": orders})


@login_required
@require_POST
def cancel_order_view(request, number):
    """Customer-initiated order cancellation.

    Allowed only while the order is still in an early state (new / accepted /
    preparing) — once it's ready, dispatched or delivered the customer must
    contact support instead. Inventory is returned automatically if it was
    already consumed.
    """
    order = _get_order_for(number, request.user)

    cancellable = {Order.Status.NEW, Order.Status.ACCEPTED, Order.Status.PREPARING}
    if order.status not in cancellable:
        messages.error(
            request,
            f"Can't cancel {order.number} — it's already {order.get_status_display()}. "
            "Contact support if you need help.",
        )
        return redirect("orders:tracking", number=order.number)

    try:
        OrderService.transition(order, Order.Status.CANCELLED, actor=request.user)
        order.refresh_from_db()
        messages.success(request, f"{order.number} has been cancelled.")
        if order.payment and order.payment.method != Payment.Method.COD and order.payment.status == Payment.Status.PAID:
            messages.info(
                request,
                "Your online payment will be refunded — please allow 3–5 working days.",
            )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages) if exc.messages else str(exc))

    return redirect("orders:tracking", number=order.number)


@login_required
@require_GET
def wishlist_list_view(request):
    """Customer's wishlist page."""
    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
    items = (
        wishlist.items.select_related("product", "product__brand", "product__category")
        .prefetch_related("product__option_groups__options")
        .order_by("-created_at")
    )
    return render(request, "orders/wishlist.html", {"wishlist": wishlist, "items": items})


@login_required
@require_POST
def wishlist_add_view(request, pk):
    """Add a product to the wishlist."""
    product = get_object_or_404(Product, pk=pk, is_available=True)
    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
    _, created = WishlistItem.objects.get_or_create(wishlist=wishlist, product=product)
    if created:
        messages.success(request, f"{product.name} added to your wishlist.")
    else:
        messages.info(request, f"{product.name} is already in your wishlist.")
    return redirect(request.META.get("HTTP_REFERER", "catalog:menu"))


@login_required
@require_POST
def wishlist_remove_view(request, pk):
    """Remove a product from the wishlist."""
    wishlist = get_object_or_404(Wishlist, user=request.user)
    item = get_object_or_404(WishlistItem, wishlist=wishlist, pk=pk)
    product_name = item.product.name
    item.delete()
    messages.success(request, f"{product_name} removed from your wishlist.")
    return redirect("orders:wishlist")


@login_required
@require_POST
def wishlist_add_quick_view(request):
    """AJAX quick-add from product card: returns JSON."""
    product_id = request.POST.get("product_id")
    if not product_id:
        return HttpResponse(
            json.dumps({"ok": False, "message": "Missing product_id."}),
            content_type="application/json",
            status=400,
        )
    try:
        product = Product.objects.get(pk=int(product_id), is_available=True)
    except (ValueError, Product.DoesNotExist):
        return HttpResponse(
            json.dumps({"ok": False, "message": "Product not found."}),
            content_type="application/json",
            status=404,
        )
    wishlist, _ = Wishlist.objects.get_or_create(user=request.user)
    _, created = WishlistItem.objects.get_or_create(wishlist=wishlist, product=product)
    return HttpResponse(
        json.dumps(
            {
                "ok": True,
                "created": created,
                "message": (
                    f"{product.name} added to your wishlist."
                    if created
                    else f"{product.name} is already in your wishlist."
                ),
            }
        ),
        content_type="application/json",
    )


@login_required
def order_tracking_view(request, number):
    order = _get_order_for(number, request.user)
    steps = [
        Order.Status.NEW,
        Order.Status.ACCEPTED,
        Order.Status.PREPARING,
        Order.Status.READY,
        Order.Status.DISPATCHED,
        Order.Status.OUT_FOR_DELIVERY,
        Order.Status.DELIVERED,
    ]
    if order.status == Order.Status.CANCELLED:
        progress = None
    else:
        progress = steps.index(order.status) if order.status in steps else 0

    # Route preview: geocode the free-text delivery address and cache the
    # coordinates on the order row. Retry on every tracking load so a transient
    # Nominatim failure doesn't leave the address stuck "pending" forever.
    if (
        order.order_type == Order.OrderType.DELIVERY
        and order.delivery_address
        and order.status != Order.Status.CANCELLED
    ):
        if order.delivery_lat is None or order.delivery_lon is None:
            result = geocode_address(order.delivery_address)
            if result:
                order.delivery_lat, order.delivery_lon = result
                order.save(update_fields=["delivery_lat", "delivery_lon"])

    # Pre-compute which products the user has already reviewed (for template check)
    reviewed_product_ids = set(
        Review.objects.filter(
            user=request.user,
            product_id__in=order.items.values_list("product_id", flat=True),
        ).values_list("product_id", flat=True)
    )

    return render(
        request,
        "orders/order_tracking.html",
        {
            "order": order,
            "steps": steps,
            "progress": progress,
            "cancelled": order.status == Order.Status.CANCELLED,
            "kitchen_lat": KITCHEN_LAT,
            "kitchen_lon": KITCHEN_LON,
            "reviewed_product_ids": reviewed_product_ids,
        },
    )


@login_required
@require_POST
def order_again_view(request, number):
    """Rebuild the cart from a past order's snapshot.

    Every OrderItem stores the product, quantity and the option labels chosen
    at purchase time. Options are matched back to the live catalog by name;
    required groups the item no longer satisfies are re-filled with defaults
    by CartService.validate_options. Dishes that are sold out or deactivated
    are skipped and reported — never silently ignored.
    """
    order = _get_order_for(number, request.user)
    added, skipped = [], []
    for item in order.items.select_related("product", "product__brand").all():
        product = item.product
        wanted = {name.strip().lower() for name in (item.options_text or "").split(",") if name.strip()}
        catalog = [
            option
            for group in product.option_groups.prefetch_related("options")
            for option in group.options.all()
        ]
        option_ids = [option.id for option in catalog if option.name.strip().lower() in wanted]
        ok, message = CartService.add(request, product, option_ids, item.quantity)
        if ok:
            added.append(f"{item.quantity} × {product.name}")
        else:
            skipped.append(f"{product.name} ({message})")

    if added:
        messages.success(request, "Added back to your cart: " + ", ".join(added) + ".")
    if skipped:
        messages.warning(request, "Not available right now — " + "; ".join(skipped) + ".")
    if not added and not skipped:
        messages.info(request, "This order has no items that can be reordered.")
    return redirect("orders:cart")


@login_required
@require_http_methods(["GET", "POST"])
def review_submit_view(request, number, item_pk):
    """Submit a review for a delivered order item."""
    order = _get_order_for(number, request.user)
    order_item = get_object_or_404(
        order.items.select_related("product"), pk=item_pk
    )

    if order.status != Order.Status.DELIVERED:
        messages.error(request, "Reviews can only be submitted for delivered orders.")
        return redirect("orders:tracking", number=order.number)

    existing = Review.objects.filter(product=order_item.product, user=request.user).first()
    if existing:
        messages.info(request, "You already reviewed this dish.")
        return redirect("orders:tracking", number=order.number)

    if request.method == "POST":
        rating = request.POST.get("rating")
        comment = (request.POST.get("comment") or "").strip()
        if not rating or not rating.isdigit() or int(rating) < 1 or int(rating) > 5:
            messages.error(request, "Please select a rating between 1 and 5 stars.")
        else:
            Review.objects.create(
                product=order_item.product,
                user=request.user,
                rating=int(rating),
                comment=comment[:1000],
                photo_url=(request.POST.get("photo_url") or "").strip()[:500],
                is_approved=True,
            )
            messages.success(request, "Thank you for your review!")
            return redirect("orders:tracking", number=order.number)

    return render(
        request,
        "orders/review_submit.html",
        {"order": order, "item": order_item},
    )


@login_required
@require_GET
def print_receipt_view(request, number):
    """Print-friendly receipt for a delivered order."""
    order = _get_order_for(number, request.user)
    if order.status != Order.Status.DELIVERED:
        messages.error(request, "Receipts are only available for delivered orders.")
        return redirect("orders:tracking", number=order.number)
    return render(
        request,
        "orders/print_receipt.html",
        {"order": order},
    )


@require_GET
@login_required
def order_status_json_view(request, number):
    order = _get_order_for(number, request.user)
    payment = getattr(order, "payment", None)
    delivery = getattr(order, "delivery", None)

    rider_position = None
    if (
        delivery
        and delivery.status in (Delivery.Status.ASSIGNED, Delivery.Status.PICKED_UP)
        and delivery.rider_lat is not None
        and delivery.rider_lon is not None
    ):
        rider_position = {
            "lat": delivery.rider_lat,
            "lon": delivery.rider_lon,
            "delivery_status": delivery.status,
            "reported_at": delivery.rider_reported_at.isoformat() if delivery.rider_reported_at else "",
        }

    return HttpResponse(
        json.dumps(
            {
                "number": order.number,
                "status": order.status,
                "status_label": order.get_status_display(),
                "eta_minutes": order.eta_minutes,
                "payment_status": payment.status if payment else "",
                "payment_method": payment.get_method_display() if payment else "",
                "updated_at": order.updated_at.isoformat(),
                "rider_position": rider_position,
            }
        ),
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# eSewa
# ----------------------------------------------------------------------
@login_required
@require_GET
def demo_payment_view(request, number):
    order = _get_order_for(number, request.user)
    payment = getattr(order, "payment", None)

    if not payment or payment.method != Payment.Method.ESEWA:
        raise Http404("No demo payment for this order.")

    if payment.status == Payment.Status.PAID:
        return redirect("orders:tracking", number=order.number)

    return render(
        request,
        "orders/demo_payment.html",
        {"order": order, "payment": payment},
    )


@login_required
@require_POST
def demo_payment_confirm_view(request, number):
    order = _get_order_for(number, request.user)
    payment = getattr(order, "payment", None)

    if not payment or payment.method != Payment.Method.ESEWA:
        raise Http404("No demo payment for this order.")

    if payment.status == Payment.Status.PAID:
        return redirect("orders:tracking", number=order.number)

    try:
        entered_amount = Decimal(request.POST.get("amount", ""))
    except Exception:
        entered_amount = Decimal("-1")

    if entered_amount != payment.amount:
        messages.error(request, "Incorrect payment amount. Please try again.")
        return redirect("orders:demo_payment", number=order.number)

    from django.utils import timezone

    payment.status = Payment.Status.PAID
    payment.transaction_id = f"DEMO-{order.number}"
    payment.paid_at = timezone.now()
    payment.payload = {"gateway": "PAKWAN_DEMO", "simulated": True}
    payment.save()

    messages.success(request, "Demo payment successful!")
    return redirect("orders:tracking", number=order.number)
@login_required
@require_GET
def esewa_initiate_view(request, number):
    order = _get_order_for(number, request.user)
    payment = getattr(order, "payment", None)
    if not payment or payment.method != Payment.Method.ESEWA:
        raise Http404("No eSewa payment for this order.")
    if payment.status == Payment.Status.PAID:
        return redirect("orders:tracking", number=order.number)
    try:
        context = payments.esewa_initiate(order)
    except payments.PaymentGatewayError as exc:
        messages.error(request, str(exc))
        return redirect("orders:tracking", number=order.number)
    return render(request, "orders/esewa_redirect.html", {"esewa": context, "order": order})


@require_http_methods(["GET", "POST"])
def esewa_verify_view(request):
    """eSewa redirects here on both success and failure (data=base64 JSON)."""
    data_b64 = request.GET.get("data") or request.POST.get("data") or ""
    if not data_b64:
        messages.error(request, "eSewa did not return a verifiable response.")
        return redirect("orders:my_orders")

    try:
        payload = payments.esewa_parse_and_verify(data_b64)
    except payments.PaymentGatewayError as exc:
        messages.error(request, str(exc))
        return redirect("orders:my_orders")

    order = Order.objects.filter(number=payload["transaction_uuid"]).first()
    if not order:
        raise Http404("Unknown eSewa transaction.")
    payment = order.payment
    payment.payload = payload

    complete = str(payload.get("status", "")).upper() == "COMPLETE"
    amount_ok = payments.esewa_amount_matches(payload, payment.amount)

    if complete and amount_ok:
        if payment.status != Payment.Status.PAID:
            from django.utils import timezone as dj_tz

            payment.status = Payment.Status.PAID
            payment.transaction_id = payload.get("transaction_code", "")
            payment.paid_at = dj_tz.now()
            payment.save()
        messages.success(request, f"Payment received — order {order.number} is confirmed.")
        return redirect("orders:tracking", number=order.number)

    payment.status = Payment.Status.FAILED
    payment.save(update_fields=["status", "payload", "updated_at"])
    messages.error(request, "eSewa reported the payment as not completed. You can retry payment or contact us.")
    return redirect("orders:payment_failed", number=order.number)


# ---------------------------------------------------------------------------
# Khalti
# ---------------------------------------------------------------------------
@login_required
@require_GET
def khalti_initiate_view(request, number):
    order = _get_order_for(number, request.user)
    payment = getattr(order, "payment", None)
    if not payment or payment.method != Payment.Method.KHALTI:
        raise Http404("No Khalti payment for this order.")
    if payment.status == Payment.Status.PAID:
        return redirect("orders:tracking", number=order.number)
    try:
        data = payments.khalti_initiate(order)
    except payments.PaymentGatewayError as exc:
        messages.error(request, str(exc))
        return redirect("orders:tracking", number=order.number)
    payment.provider_ref = data["pidx"]
    payment.save(update_fields=["provider_ref", "updated_at"])
    return redirect(data["payment_url"])


@login_required
@require_GET
def khalti_return_view(request):
    pidx = request.GET.get("pidx", "")
    purchase_order_id = request.GET.get("purchase_order_id", "")
    order = Order.objects.filter(number=purchase_order_id).first()
    if not order:
        raise Http404("Unknown Khalti transaction.")
    _get_order_for(order.number, request.user)  # permission check
    payment = order.payment

    try:
        lookup = payments.khalti_lookup(pidx)
    except payments.PaymentGatewayError as exc:
        messages.error(request, str(exc))
        return redirect("orders:tracking", number=order.number)

    payment.payload = lookup
    status = str(lookup.get("status", "")).lower()
    expected_paisa = int(Decimal(payment.amount) * 100)
    if status == "completed" and int(lookup.get("total_amount", 0)) == expected_paisa:
        if payment.status != Payment.Status.PAID:
            from django.utils import timezone

            payment.status = Payment.Status.PAID
            payment.transaction_id = lookup.get("transaction_id", "")
            payment.paid_at = timezone.now()
            payment.save()
        messages.success(request, f"Payment received — order {order.number} is confirmed.")
        return redirect("orders:tracking", number=order.number)

    payment.status = Payment.Status.FAILED
    payment.save(update_fields=["status", "payload", "updated_at"])
    messages.error(request, "Khalti reported the payment as not completed. You can retry payment or contact us.")
    return redirect("orders:payment_failed", number=order.number)


@login_required
def payment_failed_view(request, number):
    order = _get_order_for(number, request.user)
    return render(request, "orders/payment_failed.html", {"order": order})
