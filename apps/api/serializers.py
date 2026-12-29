"""Serializers for the read-mostly PAKWAN API."""
from django.db.models import Avg
from rest_framework import serializers

from apps.catalog.models import Brand, Category, Option, OptionGroup, Product, Review
from apps.orders.models import Order, OrderItem, Payment


class OptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = ["id", "name", "price_delta", "is_default"]


class OptionGroupSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, read_only=True)

    class Meta:
        model = OptionGroup
        fields = ["id", "name", "is_required", "min_select", "max_select", "options"]


class BrandSerializer(serializers.ModelSerializer):
    dish_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Brand
        fields = [
            "id", "name", "slug", "tagline", "description",
            "image_url", "accent_color", "dish_count",
        ]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class ProductSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source="brand.name", read_only=True)
    brand_slug = serializers.SlugField(source="brand.slug", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_slug = serializers.SlugField(source="category.slug", read_only=True)
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()
    option_groups = OptionGroupSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "description", "price", "image_url",
            "prep_minutes", "is_veg", "is_available", "is_featured",
            "brand_name", "brand_slug", "category_name", "category_slug",
            "average_rating", "review_count", "option_groups",
        ]

    def get_average_rating(self, obj) -> float | None:
        average = Review.objects.filter(product=obj, is_approved=True).aggregate(v=Avg("rating"))["v"]
        return round(float(average), 1) if average else None

    def get_review_count(self, obj) -> int:
        return Review.objects.filter(product=obj, is_approved=True).count()


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["product_name", "brand_name", "unit_price", "quantity", "options_text", "line_total"]


class TrackSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    order_type_label = serializers.CharField(source="get_order_type_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    payment_status = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    payment_method_label = serializers.SerializerMethodField()
    slot = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "number", "status", "status_label", "priority", "priority_label",
            "order_type", "order_type_label", "customer_name", "phone",
            "delivery_address", "notes", "subtotal", "discount_amount",
            "delivery_fee", "total", "eta_minutes", "created_at", "updated_at",
            "items", "payment_status", "payment_method", "payment_method_label", "slot",
        ]

    @staticmethod
    def _payment(obj):
        return Payment.objects.filter(order=obj).first()

    def get_payment_status(self, obj):
        payment = self._payment(obj)
        return payment.status if payment else None

    def get_payment_method(self, obj):
        payment = self._payment(obj)
        return payment.method if payment else None

    def get_payment_method_label(self, obj):
        payment = self._payment(obj)
        return payment.get_method_display() if payment else None

    def get_slot(self, obj):
        return str(obj.slot) if obj.slot_id else None
