
"""Customer authentication + profile views."""

import os

from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.orders.models import Order
from apps.orders.services import CartService

from .forms import (
    ChangePasswordForm,
    CustomerAddressForm,
    PakwanAuthForm,
    ProfileForm,
    RegisterForm,
)
from .models import CustomerAddress, User


def register_view(request):
    """Create a Customer account, log the user in, and merge any guest cart."""
    if request.user.is_authenticated:
        return redirect("catalog:home")

    form = RegisterForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)

        referrer_code = request.GET.get("ref") or request.POST.get("referral_code")

        if referrer_code:
            try:
                referrer = User.objects.get(referral_code=referrer_code)
                user.referred_by = referrer
                referrer.add_loyalty_points(100)
                messages.success(
                    request,
                    f"You were referred by {referrer.username}! Bonus points awarded.",
                )
            except User.DoesNotExist:
                messages.warning(request, "Invalid referral code.")

        user.save()
        login(request, user)
        CartService.merge_session_cart(request)

        messages.success(
            request,
            f"Welcome to Pakwan, {user.first_name or user.username}!",
        )

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)

        return redirect("catalog:home")

    return render(request, "registration/register.html", {"form": form})


def login_view(request):
    """Authenticate customers and merge their guest cart."""
    if request.user.is_authenticated:
        return redirect("catalog:home")

    form = PakwanAuthForm(request, data=request.POST or None)

    # Temporary diagnostics: do not print DATABASE_URL itself.
    print(
        "LOGIN DATABASE:",
        connection.settings_dict["ENGINE"],
        connection.settings_dict.get("HOST"),
        flush=True,
    )
    print(
        "LOGIN ENV MODE:",
        repr(os.environ.get("PAKWAN_DB")),
        flush=True,
    )
    print(
        "DATABASE URL PRESENT:",
        bool(os.environ.get("DATABASE_URL")),
        flush=True,
    )

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        CartService.merge_session_cart(request)

        messages.success(
            request,
            f"Welcome back, {user.first_name or user.username}!",
        )

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)

        if user.is_management:
            return redirect("manage_overview")

        if user.is_kitchen_staff:
            return redirect("kitchen_queue")

        return redirect("catalog:home")

    return render(request, "registration/login.html", {"form": form})


@require_http_methods(["POST"])
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("catalog:home")


@login_required
def profile_view(request):
    """Profile details, quick stats and recent orders."""
    if request.method == "POST":
        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=request.user,
        )

        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=request.user)

    pwd_form = ChangePasswordForm(request.user)

    orders = (
        Order.objects.filter(user=request.user)
        .annotate(item_count=Count("items", distinct=True))
        .order_by("-created_at")[:10]
    )

    totals = Order.objects.filter(user=request.user).aggregate(
        order_count=Count("id"),
        lifetime=Sum("total"),
    )

    context = {
        "form": form,
        "pwd_form": pwd_form,
        "orders": orders,
        "order_count": totals["order_count"] or 0,
        "lifetime_total": totals["lifetime"] or 0,
    }

    return render(request, "accounts/profile.html", context)


@login_required
@require_GET
def referral_view(request):
    """Referral page - shows user's referral code and stats."""
    referrals = request.user.referrals.all()
    referral_count = referrals.count()
    referral_bonus = referral_count * 100

    return render(
        request,
        "accounts/referral.html",
        {
            "referral_code": request.user.referral_code,
            "referral_url": request.user.referral_url,
            "referral_absolute_url": request.build_absolute_uri(
                request.user.referral_url
            ),
            "referrals": referrals,
            "referral_count": referral_count,
            "referral_bonus": referral_bonus,
        },
    )


@login_required
@require_http_methods(["POST"])
def change_password_view(request):
    """Password change from the profile page."""
    form = ChangePasswordForm(request.user, request.POST)

    if form.is_valid():
        form.save()
        update_session_auth_hash(request, request.user)
        messages.success(request, "Password changed successfully.")
    else:
        for field, errors in form.errors.items():
            for err in errors:
                messages.error(
                    request,
                    f"{field.replace('_', ' ').title()}: {err}",
                )

    return redirect("accounts:profile")


# Kept for tests that import authenticate from this module.
authenticate = authenticate


# ---------------------------------------------------------------------------
# Address book
# ---------------------------------------------------------------------------

@login_required
@require_GET
def address_book_view(request):
    """List saved delivery addresses."""
    addresses = CustomerAddress.objects.filter(
        user=request.user
    ).order_by("-is_default", "-created_at")

    return render(
        request,
        "accounts/address_book.html",
        {"addresses": addresses},
    )


@login_required
@require_http_methods(["GET", "POST"])
def address_add_view(request):
    """Add a new delivery address."""
    if request.method == "POST":
        form = CustomerAddressForm(request.POST)

        if form.is_valid():
            address = form.save(commit=False)
            address.user = request.user
            address.save()

            messages.success(request, "Address saved.")
            return redirect("accounts:address_book")
    else:
        form = CustomerAddressForm()

    return render(
        request,
        "accounts/address_form.html",
        {"form": form, "action": "Add"},
    )


@login_required
@require_http_methods(["GET", "POST"])
def address_edit_view(request, pk):
    """Edit an existing delivery address."""
    address = get_object_or_404(
        CustomerAddress,
        pk=pk,
        user=request.user,
    )

    if request.method == "POST":
        form = CustomerAddressForm(request.POST, instance=address)

        if form.is_valid():
            form.save()
            messages.success(request, "Address updated.")
            return redirect("accounts:address_book")
    else:
        form = CustomerAddressForm(instance=address)

    return render(
        request,
        "accounts/address_form.html",
        {
            "form": form,
            "action": "Edit",
            "address": address,
        },
    )


@login_required
@require_POST
def address_delete_view(request, pk):
    """Delete a saved delivery address."""
    address = get_object_or_404(
        CustomerAddress,
        pk=pk,
        user=request.user,
    )

    address.delete()
    messages.success(request, "Address removed.")

    return redirect("accounts:address_book")


@login_required
@require_POST
def address_set_default_view(request, pk):
    """Set an address as the default."""
    address = get_object_or_404(
        CustomerAddress,
        pk=pk,
        user=request.user,
    )

    address.is_default = True
    address.save(update_fields=["is_default"])

    messages.success(
        request,
        f"{address.label or address.address} set as default.",
    )

    return redirect("accounts:address_book")
