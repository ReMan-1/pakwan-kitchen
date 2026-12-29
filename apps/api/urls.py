from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import BrandViewSet, CartAPIView, CategoryViewSet, CheckoutAPIView, ProductViewSet, PromoAPIView, SlotsAPIView, TrackAPIView

router = DefaultRouter()
router.register("brands", BrandViewSet, basename="brand")
router.register("categories", CategoryViewSet, basename="category")
router.register("products", ProductViewSet, basename="product")

urlpatterns = [
    path("", include(router.urls)),
    path("cart/", CartAPIView.as_view(), name="cart"),
    path("promo/", PromoAPIView.as_view(), name="promo"),
    path("checkout/", CheckoutAPIView.as_view(), name="checkout"),
    path("slots/", SlotsAPIView.as_view(), name="slots"),
    path("track/", TrackAPIView.as_view(), name="track"),
]
