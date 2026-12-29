"""Public catalog views: home, brands, menu, product detail, search, offers, contact."""
import json
from django.conf import settings
from django.contrib import messages
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.orders.models import DeliverySlot, Order, OrderItem
from apps.orders.services import PromoService

from .forms import ContactForm, ReviewForm
from .models import Brand, Category, ContactMessage, Product, Review


def _active_promotions():
    today = timezone.localdate()
    qs = PromoService.base_queryset()
    return qs.filter(Q(valid_from__isnull=True) | Q(valid_from__lte=today)).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=today)
    )


def _trending_dishes(limit=6):
    """Most ordered available dishes from delivered orders in the last 30 days."""
    from datetime import timedelta

    cutoff = timezone.localdate() - timedelta(days=30)
    return (
        Product.objects.filter(is_available=True, brand__is_active=True)
        .annotate(
            order_count=Count(
                "order_items",
                filter=Q(
                    order_items__order__status=Order.Status.DELIVERED,
                    order_items__order__created_at__date__gte=cutoff,
                ),
            )
        )
        .filter(order_count__gt=0)
        .order_by("-order_count")[:limit]
    )


def home_view(request):
    # Featured today section - featured products first, fallback to all available
    featured_products = (
        Product.objects.filter(is_featured=True, is_available=True, brand__is_active=True)
        .select_related("brand", "category")
        .annotate(
            avg_rating=Avg("reviews__rating", filter=Q(reviews__is_approved=True)),
            review_count=Count("reviews", filter=Q(reviews__is_approved=True)),
        )
        [:8]
    )
    # Fallback: if no featured products, show some available ones
    if not featured_products:
        featured_products = (
            Product.objects.filter(is_available=True, brand__is_active=True)
            .select_related("brand", "category")
            .annotate(
                avg_rating=Avg("reviews__rating", filter=Q(reviews__is_approved=True)),
                review_count=Count("reviews", filter=Q(reviews__is_approved=True)),
            )
            [:8]
        )
    reviews = (
        Review.objects.filter(is_approved=True)
        .select_related("user", "product", "product__brand")
        .order_by("-created_at")[:3]
    )
    rating = Review.objects.filter(is_approved=True).aggregate(avg=Avg("rating"))["avg"]

    # "Daily delivery windows" = the windows bookable on one day. The table holds
    # one row per (date, window), so count today's rows — or the next day that
    # has slots when today's are over.
    today = timezone.localdate()
    slot_count = DeliverySlot.objects.filter(date=today, is_active=True).count()
    if not slot_count:
        next_day = (
            DeliverySlot.objects.filter(date__gt=today, is_active=True)
            .order_by("date")
            .values_list("date", flat=True)
            .first()
        )
        if next_day:
            slot_count = DeliverySlot.objects.filter(date=next_day, is_active=True).count()

    stats = {
        "dishes": Product.objects.filter(is_available=True).count(),
        "brands": Brand.objects.filter(is_active=True).count(),
        "slots": slot_count,
        "delivered": Order.objects.filter(status=Order.Status.DELIVERED).count(),
        "rating": round(rating, 1) if rating else None,
    }
    brands = (
        Brand.objects.filter(is_active=True)
        .annotate(dish_count=Count("products", filter=Q(products__is_available=True)))
    )

    # Storefront status line — computed from real settings, never hardcoded copy.
    now = timezone.localtime()
    open_hour = settings.KITCHEN_OPEN_HOUR
    close_hour = settings.KITCHEN_CLOSE_HOUR
    service = {
        "is_open": open_hour <= now.hour < close_hour,
        "opens": f"{open_hour:02d}:00",
        "closes": f"{close_hour:02d}:00",
        "free_delivery_above": f"{settings.FREE_DELIVERY_ABOVE:,.0f}",
    }

    # Top sales - most ordered delivered dishes
    top_sales_products_qs = (
        Product.objects.filter(
            is_available=True,
            brand__is_active=True,
            order_items__order__status=Order.Status.DELIVERED,
        )
        .select_related("brand", "category")
        .annotate(
            total_qty=Sum("order_items__quantity"),
            avg_rating=Avg("reviews__rating", filter=Q(reviews__is_approved=True)),
            review_count=Count("reviews", filter=Q(reviews__is_approved=True)),
        )
        .order_by("-total_qty")[:8]
    )
    top_sales_products = list(top_sales_products_qs)
    # Fallback: if no sales yet, show available products
    if not top_sales_products:
        top_sales_products = list(
            Product.objects.filter(is_available=True, brand__is_active=True)
            .select_related("brand", "category")
            .annotate(
                avg_rating=Avg("reviews__rating", filter=Q(reviews__is_approved=True)),
                review_count=Count("reviews", filter=Q(reviews__is_approved=True)),
            )[:8]
        )

    context = {
        "featured_products": featured_products,
        "top_sales_products": top_sales_products,
        "brands": brands,
        "promotions": _active_promotions()[:3],
        "categories": Category.objects.all(),
        "reviews": reviews,
        "stats": stats,
        "service": service,
    }
    return render(request, "catalog/home.html", context)


def brands_view(request):
    brands = Brand.objects.filter(is_active=True).annotate(
        dish_count=Count("products", filter=Q(products__is_available=True))
    )
    return render(request, "catalog/brands.html", {"brands": brands})


def brand_detail_view(request, slug):
    brand = get_object_or_404(Brand, slug=slug, is_active=True)
    products = (
        Product.objects.filter(brand=brand)
        .select_related("category")
        .prefetch_related("option_groups__options")
    )
    return render(request, "catalog/brand_detail.html", {"brand": brand, "products": products})


def raat_bhari_menu_view(request):
    """Raat Bhari Kitchen brand menu — products grouped by category as sections."""
    brand = get_object_or_404(Brand, slug="raat-bhari-kitchen", is_active=True)
    query = request.GET.get("q", "").strip()

    products = (
        Product.objects.filter(brand=brand, is_available=True)
        .select_related("category")
        .order_by("category__sort_order", "name")
    )
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )

    # Group products by category
    categories = {}
    for p in products:
        cat = p.category
        if cat.slug not in categories:
            categories[cat.slug] = {
                "category": cat,
                "products": [],
            }
        categories[cat.slug]["products"].append(p)

    # Order categories by sort_order
    ordered_cats = sorted(categories.values(), key=lambda c: c["category"].sort_order)

    return render(
        request,
        "catalog/raat_bhari_menu.html",
        {
            "brand": brand,
            "categories": ordered_cats,
            "query": query,
        },
    )


def menu_view(request):
    """All dishes with optional filters: ?brand=&category=&veg=&q=&allergens=&grouped=1"""
    products = (
        Product.objects.filter(brand__is_active=True, is_available=True)
        .select_related("brand", "category")
        .prefetch_related("option_groups__options")
        .order_by("brand__sort_order", "brand__name", "category__sort_order", "name")
    )

    brand_slug = request.GET.get("brand", "")
    category_slug = request.GET.get("category", "")
    veg = request.GET.get("veg", "")
    query = request.GET.get("q", "").strip()
    allergens = request.GET.getlist("allergen")
    grouped = request.GET.get("grouped", "1")  # default: group by brand sections

    if brand_slug:
        products = products.filter(brand__slug=brand_slug)
    if category_slug:
        products = products.filter(category__slug=category_slug)
    if veg == "veg":
        products = products.filter(is_veg=True)
    elif veg == "nonveg":
        products = products.filter(is_veg=False)
    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(brand__name__icontains=query)
        )
    # Filter out dishes containing selected allergens
    if allergens:
        for allergen in allergens:
            field_name = f"contains_{allergen}"
            if hasattr(Product, field_name):
                products = products.filter(**{field_name: False})

    # Group products by brand for sectioned display
    brands_with_products = []
    if grouped == "1":
        from itertools import groupby
        for brand_key, brand_products in groupby(products, key=lambda p: p.brand):
            prod_list = list(brand_products)
            # Further group by category within brand
            categories_with_products = []
            for cat_key, cat_products in groupby(prod_list, key=lambda p: p.category):
                categories_with_products.append({
                    "category": cat_key,
                    "products": list(cat_products),
                })
            brands_with_products.append({
                "brand": brand_key,
                "categories": categories_with_products,
                "dish_count": len(prod_list),
            })

    return render(
        request,
        "catalog/menu.html",
        {
            "products": products,
            "brands": Brand.objects.filter(is_active=True),
            "categories": Category.objects.all(),
            "brands_with_products": brands_with_products,
            "current": {
                "brand": brand_slug,
                "category": category_slug,
                "veg": veg,
                "q": query,
                "allergens": allergens,
                "grouped": grouped,
            },
        },
    )


def product_detail_view(request, pk):
    product = get_object_or_404(
        Product.objects.select_related("brand", "category").prefetch_related(
            "option_groups__options"
        ),
        pk=pk,
        brand__is_active=True,
    )

    user_review = None
    if request.user.is_authenticated:
        user_review = Review.objects.filter(product=product, user=request.user).first()

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{reverse_login()}?next={product.get_absolute_url()}")
        form = ReviewForm(request.POST, instance=user_review)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, "Thanks for your review!")
            return redirect(product.get_absolute_url())
    else:
        form = ReviewForm(instance=user_review)

    approved_reviews = Review.objects.filter(product=product, is_approved=True)
    review_count = approved_reviews.count()
    avg = approved_reviews.aggregate(average=Avg("rating"))["average"] or 0

    rating_breakdown = [
        {
            "stars": stars,
            "count": approved_reviews.filter(rating=stars).count(),
            "pct": round(approved_reviews.filter(rating=stars).count() * 100.0 / review_count)
            if review_count
            else 0,
        }
        for stars in range(5, 0, -1)
    ]
    # Reviewers who have actually ordered (and not cancelled) this dish — used for
    # the "Verified order" badge. Real data, no invented trust marks.
    verified_ids = set(
        OrderItem.objects.filter(product=product)
        .exclude(order__status=Order.Status.CANCELLED)
        .values_list("order__user_id", flat=True)
    )

    reviews = approved_reviews.select_related("user").order_by("-created_at")[:10]
    related = Product.objects.filter(brand=product.brand, is_available=True).exclude(pk=product.pk)[:3]

    # Track recently viewed (session-based, works for guests and logged-in users)
    recently_viewed = request.session.get("pakwan_recently_viewed", [])
    recently_viewed = [pid for pid in recently_viewed if pid != product.pk]
    recently_viewed.insert(0, product.pk)
    recently_viewed = recently_viewed[:6]  # keep last 6
    request.session["pakwan_recently_viewed"] = recently_viewed

    # Fetch the recently viewed product objects
    recent_products = (
        Product.objects.filter(pk__in=recently_viewed, is_available=True, brand__is_active=True)
        .select_related("brand", "category")
    )
    # Order them to match the session order (most recent first)
    recent_dict = {p.pk: p for p in recent_products}
    recent_products = [recent_dict[pid] for pid in recently_viewed if pid in recent_dict]

    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "reviews": reviews,
            "review_count": review_count,
            "average_rating": round(float(avg), 1),
            "summary_stars": int(round(avg)),
            "rating_breakdown": rating_breakdown,
            "verified_ids": verified_ids,
            "form": form,
            "user_review": user_review,
            "related_products": related,
            "recently_viewed_products": recent_products,
        },
    )


def reverse_login():
    from django.urls import reverse

    return reverse("accounts:login")


def search_view(request):
    query = request.GET.get("q", "").strip()
    if not query:
        return redirect("catalog:menu")
    products = (
        Product.objects.filter(brand__is_active=True)
        .filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(brand__name__icontains=query))
        .select_related("brand", "category")
        .prefetch_related("option_groups__options")
    )
    return render(
        request,
        "catalog/search_results.html",
        {"products": products, "query": query},
    )


@require_GET
def price_comparison_view(request):
    """Compare prices of the same dish across different brands."""
    dish_name = request.GET.get("dish", "").strip()
    if not dish_name:
        return redirect("catalog:menu")
    products = (
        Product.objects.filter(brand__is_active=True, is_available=True)
        .filter(name__icontains=dish_name)
        .select_related("brand", "category")
        .order_by("brand__name", "price")
    )
    # Group by similar dish name (base name without size/flavor)
    from collections import defaultdict
    grouped = defaultdict(list)
    for p in products:
        # Simple grouping by first word(s) of name
        base_name = " ".join(p.name.split()[:2])
        grouped[base_name].append(p)
    return render(
        request,
        "catalog/price_comparison.html",
        {
            "dish_name": dish_name,
            "grouped_products": dict(grouped),
        },
    )


@require_GET
def search_suggestions_view(request):
    """JSON autocomplete endpoint for the search bar."""
    query = request.GET.get("q", "").strip()
    if not query or len(query) < 2:
        return HttpResponse(json.dumps({"suggestions": []}), content_type="application/json")
    products = (
        Product.objects.filter(brand__is_active=True, is_available=True)
        .filter(Q(name__icontains=query) | Q(brand__name__icontains=query))
        .select_related("brand", "category")[:8]
    )
    suggestions = [
        {
            "name": p.name,
            "brand": p.brand.name,
            "price": f"{p.price:.0f}",
            "image": p.image_url,
            "url": p.get_absolute_url(),
        }
        for p in products
    ]
    return HttpResponse(json.dumps({"suggestions": suggestions}), content_type="application/json")


def offers_view(request):
    promotions = _active_promotions()
    picks = Product.objects.filter(is_featured=True, is_available=True).select_related("brand")
    return render(request, "catalog/offers.html", {"promotions": promotions, "picks": picks})


@require_http_methods(["GET", "POST"])
def contact_view(request):
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Message received — we reply within one working day.")
            return redirect("catalog:contact")
        messages.error(request, "Please correct the highlighted fields.")
    else:
        form = ContactForm()
    return render(request, "catalog/contact.html", {"form": form})


def category_products_view(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = (
        Product.objects.filter(category=category, brand__is_active=True)
        .select_related("brand", "category")
        .prefetch_related("option_groups__options")
    )
    return render(
        request,
        "catalog/menu.html",
        {
            "products": products,
            "brands": Brand.objects.filter(is_active=True),
            "categories": Category.objects.all(),
            "current": {"category": category.slug},
            "heading": category.name,
        },
    )


# Site-wide error pages are handled by config.urls (handler403/404/500).
