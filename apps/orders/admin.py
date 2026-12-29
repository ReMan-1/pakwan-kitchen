from django.contrib import admin

from .models import Cart, CartItem, DeliverySlot, Order, OrderItem, Payment, Promotion


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "brand_name", "unit_price", "options_text", "line_total")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "user", "status", "priority", "order_type", "total", "created_at")
    list_filter = ("status", "priority", "order_type", "created_at")
    search_fields = ("number", "customer_name", "phone", "user__username")
    inlines = [OrderItemInline]
    date_hierarchy = "created_at"
    readonly_fields = ("number", "subtotal", "discount_amount", "delivery_fee", "total")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "method", "status", "amount", "paid_at")
    list_filter = ("method", "status")
    search_fields = ("order__number",)


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "discount_type", "discount_value", "times_used", "usage_limit", "is_active")
    list_editable = ("is_active",)
    search_fields = ("code", "name")


@admin.register(DeliverySlot)
class DeliverySlotAdmin(admin.ModelAdmin):
    list_display = ("date", "start_time", "end_time", "capacity", "is_active")
    list_filter = ("date", "is_active")


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("user", "item_count", "updated_at")

    @admin.display(description="Items")
    def item_count(self, obj):
        return obj.items.count()


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("cart", "product", "quantity")
