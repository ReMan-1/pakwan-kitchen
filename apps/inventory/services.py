"""Inventory services: consumption on preparation, restocking, availability sync.

Everything mutates stock inside a DB transaction and writes a StockMovement
ledger row per change, so stock can always be audited.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Ingredient, RecipeLine, StockMovement


def low_stock_ingredients():
    """Ingredients at or below their reorder level (oldest risk first)."""
    return Ingredient.objects.filter(is_active=True).filter(
        current_stock__lte=F("reorder_level")
    )


def _sync_product_availability(ingredient):
    """Disable products whose recipes contain *ingredient* while stock is zero,
    and re-enable them automatically once stock is back above zero."""
    affected = ingredient.recipe_lines.select_related("product")
    for line in affected:
        product = line.product
        if ingredient.current_stock <= 0:
            # Outage: take the product off the menu while it's available.
            if product.is_available:
                product.is_available = False
                product.save(update_fields=["is_available"])
        elif not product.is_available:
            # Re-enable only if every other ingredient in the recipe has stock too.
            others = product.recipe_lines.select_related("ingredient").exclude(
                ingredient=ingredient
            )
            if all(o.ingredient.current_stock > 0 for o in others):
                product.is_available = True
                product.save(update_fields=["is_available"])


@transaction.atomic
def consume_for_order(order, actor=None):
    """Deduct every recipe ingredient for each order item.

    Called exactly once, when the kitchen moves an order to PREPARING.
    Raises ValidationError listing any ingredient with insufficient stock —
    in that case nothing is deducted.
    """
    from django.core.exceptions import ValidationError

    if order.inventory_consumed_at is not None:
        return []  # already consumed — never double-deduct

    # Pre-flight: verify all quantities are available before touching stock.
    requirements = {}
    for item in order.items.select_related("product"):
        for line in item.product.recipe_lines.select_related("ingredient"):
            needed = line.qty_per_serving * item.quantity
            requirements[line.ingredient_id] = requirements.get(line.ingredient_id, 0) + needed

    if requirements:
        stocked = {i.id: i for i in Ingredient.objects.filter(id__in=requirements.keys())}
        shortages = []
        for ingredient_id, needed in requirements.items():
            ingredient = stocked[ingredient_id]
            if ingredient.current_stock < needed:
                shortages.append(
                    f"{ingredient.name}: need {needed:g} {ingredient.unit}, "
                    f"have {ingredient.current_stock:g}"
                )
        if shortages:
            raise ValidationError("Insufficient stock — " + "; ".join(shortages))

        # Apply deductions + ledger rows.
        for item in order.items.select_related("product"):
            for line in item.product.recipe_lines.select_related("ingredient"):
                needed = line.qty_per_serving * item.quantity
                ingredient = Ingredient.objects.select_for_update().get(pk=line.ingredient_id)
                ingredient.current_stock -= needed
                ingredient.save(update_fields=["current_stock"])
                StockMovement.objects.create(
                    ingredient=ingredient,
                    delta=-needed,
                    reason=StockMovement.Reasons.ORDER,
                    reference=order.number,
                    created_by=actor,
                )
                _sync_product_availability(ingredient)

    order.inventory_consumed_at = timezone.now()
    order.save(update_fields=["inventory_consumed_at"])
    return low_stock_ingredients()


@transaction.atomic
def restock_ingredient(ingredient, quantity, actor=None, note=""):
    """Add stock and log the movement; re-enables affected dishes."""
    from decimal import Decimal

    quantity = Decimal(str(quantity)).quantize(Decimal("0.001"))
    if quantity <= 0:
        from django.core.exceptions import ValidationError

        raise ValidationError("Restock quantity must be positive.")
    ingredient.current_stock += quantity
    ingredient.save(update_fields=["current_stock"])
    StockMovement.objects.create(
        ingredient=ingredient,
        delta=quantity,
        reason=StockMovement.Reasons.RESTOCK,
        reference=note[:32],
        created_by=actor,
    )
    _sync_product_availability(ingredient)
    return ingredient


@transaction.atomic
def return_for_cancelled_order(order, actor=None):
    """Restore ingredients when an already-prepared order is cancelled."""
    from django.core.exceptions import ValidationError

    if order.inventory_consumed_at is None:
        return []  # nothing was consumed

    for item in order.items.select_related("product"):
        for line in item.product.recipe_lines.select_related("ingredient"):
            amount = line.qty_per_serving * item.quantity
            ingredient = Ingredient.objects.select_for_update().get(pk=line.ingredient_id)
            ingredient.current_stock += amount
            ingredient.save(update_fields=["current_stock"])
            StockMovement.objects.create(
                ingredient=ingredient,
                delta=amount,
                reason=StockMovement.Reasons.RETURN,
                reference=order.number,
                created_by=actor,
            )
            _sync_product_availability(ingredient)

    order.inventory_consumed_at = None
    order.save(update_fields=["inventory_consumed_at"])
    return low_stock_ingredients()


@transaction.atomic
def record_wastage(ingredient, quantity, actor=None):
    if quantity <= 0:
        raise ValidationError("Wastage quantity must be positive.")
    ingredient.current_stock -= quantity
    if ingredient.current_stock < 0:
        raise ValidationError(f"Cannot waste more than current stock ({ingredient.current_stock:g} {ingredient.unit}).")
    ingredient.save(update_fields=["current_stock"])
    StockMovement.objects.create(
        ingredient=ingredient,
        delta=-quantity,
        reason=StockMovement.Reasons.WASTAGE,
        created_by=actor,
    )
    _sync_product_availability(ingredient)
    return ingredient


def product_requirements(product, quantity=1):
    """Ingredient breakdown for a product — used on product pages."""
    return [
        {
            "ingredient": line.ingredient,
            "qty": line.qty_per_serving * quantity,
            "available": line.ingredient.current_stock >= line.qty_per_serving * quantity,
        }
        for line in product.recipe_lines.select_related("ingredient")
    ]
