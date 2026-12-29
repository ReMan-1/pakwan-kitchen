"""Catalog models: brands, categories, products, options, reviews, messages."""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse


class Brand(models.Model):
    """One of the virtual restaurant brands served by the cloud kitchen."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    tagline = models.CharField(max_length=140, blank=True)
    description = models.TextField(blank=True)
    image_url = models.URLField("image URL", max_length=500, blank=True)
    accent_color = models.CharField(max_length=7, default="#F05A24")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:brand_detail", kwargs={"slug": self.slug})

    @property
    def available_products(self):
        return self.products.filter(is_available=True)


class Category(models.Model):
    """Menu section (Dumplings, Thali, Burgers, Noodles, Desserts, Beverages)."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """A sellable dish. Price is the single source of truth for pricing."""

    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(0)]
    )
    image_url = models.URLField("image URL", max_length=500, blank=True)
    prep_minutes = models.PositiveSmallIntegerField(default=15)
    is_veg = models.BooleanField(default=False)
    is_available = models.BooleanField(
        default=True,
        help_text="Turned off automatically when a recipe ingredient runs out.",
    )
    is_featured = models.BooleanField(default=False)
    option_groups = models.ManyToManyField(
        "OptionGroup", blank=True, related_name="products"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Allergen information
    contains_nuts = models.BooleanField(default=False)
    contains_peanuts = models.BooleanField(default=False)
    contains_dairy = models.BooleanField(default=False)
    contains_eggs = models.BooleanField(default=False)
    contains_soy = models.BooleanField(default=False)
    contains_gluten = models.BooleanField(default=False)
    contains_fish = models.BooleanField(default=False)
    contains_shellfish = models.BooleanField(default=False)
    contains_sesame = models.BooleanField(default=False)
    contains_celery = models.BooleanField(default=False)
    contains_lupin = models.BooleanField(default=False)
    contains_mustard = models.BooleanField(default=False)
    contains_molluscs = models.BooleanField(default=False)
    contains_sulphites = models.BooleanField(default=False)

    class Meta:
        ordering = ["brand__sort_order", "category__sort_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=("brand", "slug"), name="uniq_product_slug_per_brand")
        ]

    def __str__(self) -> str:
        return f"{self.brand.name} — {self.name}"

    def get_absolute_url(self):
        return reverse("catalog:product_detail", kwargs={"pk": self.pk})

    @property
    def is_sold_out(self) -> bool:
        return not self.is_available


class OptionGroup(models.Model):
    """Customisation group, e.g. 'Spice level' or 'Make it a combo'."""

    name = models.CharField(max_length=80)
    is_required = models.BooleanField(default=False)
    min_select = models.PositiveSmallIntegerField(default=0)
    max_select = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self):
        if self.max_select < self.min_select:
            raise ValueError("max_select cannot be lower than min_select")


class Option(models.Model):
    """One selectable choice inside an option group, with a price delta."""

    group = models.ForeignKey(OptionGroup, on_delete=models.CASCADE, related_name="options")
    name = models.CharField(max_length=80)
    price_delta = models.DecimalField(
        max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    is_default = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["group__name", "sort_order", "id"]

    def __str__(self) -> str:
        if self.price_delta:
            return f"{self.name} (+Rs. {self.price_delta:.0f})"
        return self.name


class Review(models.Model):
    """Customer review — one per user per product."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    comment = models.TextField(max_length=1000, blank=True)
    photo_url = models.URLField("photo URL", max_length=500, blank=True, help_text="Customer food photo")
    is_approved = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=("product", "user"), name="uniq_review_per_user_product")
        ]

    def __str__(self) -> str:
        return f"{self.product.name} — {self.rating}★ by {self.user}"


class ContactMessage(models.Model):
    """Contact-form submissions from the customer site."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=15, blank=True)
    subject = models.CharField(max_length=120, blank=True)
    message = models.TextField(max_length=2000)
    is_handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} — {self.subject or 'General enquiry'}"
