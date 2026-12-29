from django.contrib import admin

from .models import Ingredient, RecipeLine, StockMovement


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "current_stock", "reorder_level", "cost_per_unit", "is_low", "is_active")
    list_editable = ("is_active",)
    search_fields = ("name",)


@admin.register(RecipeLine)
class RecipeLineAdmin(admin.ModelAdmin):
    list_display = ("product", "ingredient", "qty_per_serving")
    search_fields = ("product__name", "ingredient__name")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("ingredient", "delta", "reason", "reference", "created_at", "created_by")
    list_filter = ("reason",)
    search_fields = ("ingredient__name", "reference")
    readonly_fields = ("created_at",)
