"""Role-based access control helpers shared by every app."""
from functools import wraps
from urllib.parse import quote

from django.contrib.auth import REDIRECT_FIELD_NAME
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse


def resolve_user_role(user) -> str:
    """Effective role string ('' for anonymous users)."""
    if not getattr(user, "is_authenticated", False):
        return ""
    return user.role


def user_has_role(user, roles) -> bool:
    """True when *user* holds one of *roles* (superuser always passes)."""
    role = resolve_user_role(user)
    if not role:
        return False
    if getattr(user, "is_superuser", False):
        return True
    return role in roles


def role_required(*roles, login_url=None):
    """View decorator: allow only the listed roles.

    Anonymous visitors are redirected to the login page with a ?next=... back
    link; authenticated users without a matching role get a 403 page. Every
    staff-facing view in the project is protected with this decorator.
    """
    allowed = tuple(roles)

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                target = login_url or reverse("accounts:login")
                return redirect(f"{target}?{REDIRECT_FIELD_NAME}={quote(request.get_full_path())}")
            if not user_has_role(user, allowed):
                raise PermissionDenied(
                    "Your role does not have permission to access this area."
                )
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


# Frequently used bundles — keep the role tuples in one place.
CUSTOMER_ONLY = ("customer",)
KITCHEN_ROLES = ("kitchen", "admin", "superadmin")
MANAGEMENT_ROLES = ("admin", "superadmin")
ALL_STAFF_ROLES = ("kitchen", "admin", "superadmin")


class RoleRequiredMixin:
    """Class-based view variant of role_required."""

    required_roles: tuple = ()
    redirect_field_name = REDIRECT_FIELD_NAME

    def get_required_roles(self) -> tuple:
        return self.required_roles

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return self.handle_no_permission()
        if not user_has_role(user, self.get_required_roles()):
            raise PermissionDenied("Your role does not have permission to access this area.")
        return super().dispatch(request, *args, **kwargs)
