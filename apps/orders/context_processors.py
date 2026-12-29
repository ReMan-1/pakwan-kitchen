"""Template context processor: live cart badge for the header."""
from django.conf import settings


def cart_summary(request):
    """Expose the number of items in the active cart to every template."""
    if request.path.startswith(("/kitchen/", "/manage/", "/admin/")):
        return {"cart_count": 0}
    try:
        from .services import CartService

        return {"cart_count": CartService.count(request)}
    except Exception:
        # DB not ready / no tables yet — never break rendering over a badge.
        return {"cart_count": 0}
