"""JSON API views: catalog reads, cart mutations, promo, checkout, slots, tracking.

Authentication uses Django sessions (same origin as the web app). Unsafe
methods therefore require the CSRF token header — the front-end fetch helper
sends it automatically.
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import unquote

from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import QueryDict
from django.urls import reverse
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Brand, Category, Product
from apps.orders.forms import CheckoutForm
from apps.orders.models import Order, Payment
from apps.orders.services import (
    SESSION_PROMO_KEY,
    CartService,
    OrderService,
    PromoService,
    SlotService,
)

from .serializers import BrandSerializer, CategorySerializer, ProductSerializer, TrackSerializer


def _cart_totals_payload(request, order_type="delivery") -> dict:
    totals = CartService.totals(request, order_type=order_type)
    promo = totals["promo"]
    lines = [
        {
            "ref": line["ref"],
            "product_id": line["product"].pk,
            "name": line["product"].name,
            "brand": line["product"].brand.name,
            "options": line["options_label"],
            "qty": line["qty"],
            "unit_price": str(line["unit_price"]),
            "line_total": str(line["line_total"]),
            "image": line["product"].image_url,
            "is_veg": line["product"].is_veg,
            "is_available": line["is_available"],
        }
        for line in totals["lines"]
    ]
    return {
        "count": totals["count"],
        "lines": lines,
        "subtotal": str(totals["subtotal"]),
        "discount": str(totals["discount"]),
        "delivery_fee": str(totals["delivery_fee"]),
        "total": str(totals["total"]),
        "promo_code": totals["promo_code"],
        "promo_name": promo.name if promo else "",
        "free_delivery": bool(promo and promo.free_delivery),
    }


def _option_ids_from(data):
    """Read option ids from form-encoded or JSON bodies."""
    if hasattr(data, "getlist"):
        return data.getlist("option_ids") or data.getlist("option_ids[]")
    ids = data.get("option_ids") or []
    if isinstance(ids, (list, tuple)):
        return list(ids)
    return [ids]


def _as_form_data(data) -> QueryDict:
    """Normalise a JSON body into a QueryDict for Django forms."""
    if hasattr(data, "getlist"):
        return data
    query = QueryDict(mutable=True)
    for key, value in (data or {}).items():
        if isinstance(value, (list, tuple)):
            query.setlist(key, value)
        else:
            query[key] = value
    return query


# ---------------------------------------------------------------------------
# catalog
# ---------------------------------------------------------------------------
class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BrandSerializer
    lookup_field = "slug"

    def get_queryset(self):
        return (
            Brand.objects.filter(is_active=True)
            .annotate(dish_count=Count("products", filter=Q(products__is_available=True)))
            .order_by("sort_order", "name")
        )


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.order_by("sort_order", "name")
    serializer_class = CategorySerializer
    lookup_field = "slug"


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductSerializer

    def get_queryset(self):
        params = self.request.query_params
        queryset = (
            Product.objects.filter(is_available=True, brand__is_active=True)
            .select_related("brand", "category")
            .prefetch_related("option_groups__options")
            .order_by("brand__sort_order", "category__sort_order", "name")
        )
        brand = params.get("brand")
        if brand:
            queryset = queryset.filter(brand__slug=brand)
        category = params.get("category")
        if category:
            queryset = queryset.filter(category__slug=category)
        veg = params.get("veg")
        if veg in ("1", "true", "veg"):
            queryset = queryset.filter(is_veg=True)
        elif veg in ("0", "false", "nonveg"):
            queryset = queryset.filter(is_veg=False)
        query = params.get("q")
        if query:
            queryset = queryset.filter(Q(name__icontains=query) | Q(description__icontains=query))
        for param, lookup in (("min_price", "price__gte"), ("max_price", "price__lte")):
            raw = params.get(param)
            if raw:
                try:
                    queryset = queryset.filter(**{lookup: Decimal(raw)})
                except (InvalidOperation, ValueError):
                    continue  # ignore malformed filters rather than 500-ing
        featured = params.get("featured")
        if featured in ("1", "true"):
            queryset = queryset.filter(is_featured=True)
        return queryset


# ---------------------------------------------------------------------------
# cart
# ---------------------------------------------------------------------------
class CartAPIView(APIView):
    """GET = totals, POST = {action: add|update|remove|clear, ...}."""

    permission_classes = [AllowAny]

    def get(self, request):
        order_type = request.query_params.get("order_type", "delivery")
        return Response(_cart_totals_payload(request, order_type=order_type))

    def post(self, request):
        action = request.data.get("action", "add")
        if action == "add":
            product = Product.objects.select_related("brand").filter(
                pk=request.data.get("product_id")
            ).first()
            if not product:
                return Response(
                    {"ok": False, "message": "That dish could not be found."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                qty = int(request.data.get("qty", 1))
            except (TypeError, ValueError):
                qty = 1
            ok, message = CartService.add(
                request, product, _option_ids_from(request.data), qty
            )
            payload = {"ok": ok, "message": message}
            payload.update(_cart_totals_payload(request))
            return Response(payload, status=status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST)

        if action in ("update", "remove"):
            ref = request.data.get("ref", "")
            try:
                qty = int(request.data.get("qty", 0 if action == "remove" else 1))
            except (TypeError, ValueError):
                qty = 1 if action == "update" else 0
            ok, message = CartService.update(request, ref, qty)
            payload = {"ok": ok, "message": message}
            payload.update(_cart_totals_payload(request))
            return Response(payload, status=status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST)

        if action == "clear":
            CartService.clear(request)
            payload = {"ok": True, "message": "Cart cleared."}
            payload.update(_cart_totals_payload(request))
            return Response(payload)

        return Response({"ok": False, "message": "Unknown action."}, status=status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# promotions
# ---------------------------------------------------------------------------
class PromoAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        from django.utils import timezone

        today = timezone.localdate()
        promotions = [
            {
                "code": promo.code,
                "name": promo.name,
                "description": promo.description,
                "discount_type": promo.discount_type,
                "discount_value": str(promo.discount_value),
                "min_subtotal": str(promo.min_subtotal),
                "free_delivery": promo.free_delivery,
            }
            for promo in PromoService.base_queryset()
            if promo.is_live(today)
        ]
        return Response({"promotions": promotions})

    def post(self, request):
        code = (request.data.get("code") or "").strip()
        promo, discount, error = PromoService.validate(code, CartService.subtotal(request))
        if error:
            if SESSION_PROMO_KEY in request.session:
                del request.session[SESSION_PROMO_KEY]
                request.session.modified = True
            payload = {"ok": False, "message": error}
            payload.update(_cart_totals_payload(request))
            return Response(payload, status=status.HTTP_400_BAD_REQUEST)

        request.session[SESSION_PROMO_KEY] = promo.code
        request.session.modified = True
        payload = {
            "ok": True,
            "message": f"Promo '{promo.code}' applied — you save Rs. {discount:g}.",
        }
        payload.update(_cart_totals_payload(request))
        return Response(payload)


# ---------------------------------------------------------------------------
# checkout / slots / tracking
# ---------------------------------------------------------------------------
class CheckoutAPIView(APIView):
    """Create an order from the caller's cart. Requires an authenticated session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        form = CheckoutForm(_as_form_data(request.data), slot_queryset=SlotService.bookable_slots())
        if not form.is_valid():
            return Response({"ok": False, "errors": form.errors}, status=status.HTTP_400_BAD_REQUEST)
        try:
            items, _lines = CartService.snapshot(request, strict=True)
            promo_code = request.session.get(SESSION_PROMO_KEY, "")
            order, payment = OrderService.place_order(
                user=request.user,
                items=items,
                promo_code=promo_code,
                cleaned=form.cleaned_data,
            )
        except ValidationError as exc:
            parts = getattr(exc, "messages", None) or [str(exc)]
            return Response({"ok": False, "message": "; ".join(parts)}, status=status.HTTP_400_BAD_REQUEST)

        if SESSION_PROMO_KEY in request.session:
            del request.session[SESSION_PROMO_KEY]
            request.session.modified = True

        next_step = {"cod": "success", "esewa": "esewa_initiate", "khalti": "khalti_initiate"}[payment.method]
        return Response(
            {
                "ok": True,
                "order": {
                    "number": order.number,
                    "status": order.status,
                    "total": str(order.total),
                    "eta_minutes": order.eta_minutes,
                },
                "payment": {"method": payment.method, "status": payment.status, "amount": str(payment.amount)},
                "next": next_step,
                "redirect": {
                    "success": reverse("orders:checkout_success", args=[order.number]),
                    "tracking": reverse("orders:tracking", args=[order.number]),
                    "esewa_initiate": reverse("orders:esewa_initiate", args=[order.number]),
                    "khalti_initiate": reverse("orders:khalti_initiate", args=[order.number]),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class SlotsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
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
        return Response({"slots": slots})


class TrackAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        number = unquote(request.query_params.get("number", "")).strip()
        if not number:
            return Response(
                {"ok": False, "message": "Provide the order number, e.g. /api/track/?number=PKW2401010001"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order = Order.objects.select_related("user", "slot", "promo").filter(number=number).first()
        if not order:
            return Response({"ok": False, "message": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        if order.user_id != request.user.pk and not request.user.is_kitchen_staff:
            return Response(
                {"ok": False, "message": "You cannot view this order."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(TrackSerializer(order).data)
