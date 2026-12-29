"""Inventory models: ingredients, product recipes and stock movements."""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Ingredient(models.Model):
    """Raw material tracked by the kitchen. Stock is kept in the chosen unit."""

    class Units(models.TextChoices):
        KG = "kg", "Kilogram"
        GM = "g", "Gram"
        LTR = "l", "Litre"
        ML = "ml", "Millilitre"
        PC = "pc", "Piece"

    name = models.CharField(max_length=120, unique=True)
    unit = models.CharField(max_length=10, choices=Units.choices, default=Units.KG)
    current_stock = models.DecimalField(
        max_digits=10, decimal_places=3, default=0, validators=[MinValueValidator(0)]
    )
    reorder_level = models.DecimalField(
        max_digits=10, decimal_places=3, default=5, validators=[MinValueValidator(0)]
    )
    cost_per_unit = models.DecimalField(
        max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.current_stock:g} {self.unit})"

    @property
    def is_low(self) -> bool:
        return self.current_stock <= self.reorder_level


class RecipeLine(models.Model):
    """How much of one ingredient goes into one serving of a product."""

    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="recipe_lines")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="recipe_lines")
    qty_per_serving = models.DecimalField(
        max_digits=10, decimal_places=3, default=0, validators=[MinValueValidator(0)]
    )

    class Meta:
        ordering = ["product__name", "ingredient__name"]
        constraints = [
            models.UniqueConstraint(fields=("product", "ingredient"), name="uniq_recipe_line")
        ]
        verbose_name = "recipe line"
        verbose_name_plural = "recipe lines"

    def __str__(self) -> str:
        return f"{self.product.name}: {self.qty_per_serving:g} {self.ingredient.unit} {self.ingredient.name}"


class StockMovement(models.Model):
    """Append-only ledger of every stock change."""

    class Reasons(models.TextChoices):
        INITIAL = "initial", "Opening stock"
        ORDER = "order", "Order preparation"
        RESTOCK = "restock", "Restock"
        RETURN = "return", "Order cancelled — returned"
        WASTAGE = "wastage", "Wastage"
        ADJUSTMENT = "adjustment", "Manual adjustment"

    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="movements")
    delta = models.DecimalField(max_digits=10, decimal_places=3)
    reason = models.CharField(max_length=20, choices=Reasons.choices)
    reference = models.CharField(max_length=32, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        sign = "+" if self.delta >= 0 else ""
        return f"{sign}{self.delta:g} {self.ingredient.unit} {self.ingredient.name} ({self.reason})"
