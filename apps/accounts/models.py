"""Custom user model with platform roles for PAKWAN."""
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """User with a single, explicit platform role.

    Roles drive every permission decision in the app (see accounts.decorators).
    """
    profile_picture = models.ImageField(
    upload_to="profile_pictures/",
    blank=True,
    null=True,
)

    class Roles(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        KITCHEN = "kitchen", "Kitchen Staff"
        RIDER = "rider", "Rider"
        ADMIN = "admin", "Administrator"
        SUPERADMIN = "superadmin", "Super Administrator"

    # Email is the primary contact channel for orders — make it unique.
    email = models.EmailField("email address", unique=True)
    role = models.CharField(
        "role",
        max_length=20,
        choices=Roles.choices,
        default=Roles.CUSTOMER,
        db_index=True,
        help_text="Controls which dashboards and actions this user may access.",
    )
    phone = models.CharField("phone", max_length=15, blank=True)
    address = models.CharField("delivery address", max_length=255, blank=True)
    loyalty_points = models.PositiveIntegerField(default=0, help_text="Accumulated loyalty points")
    loyalty_level = models.CharField(
        max_length=10,
        choices=[("bronze", "Bronze"), ("silver", "Silver"), ("gold", "Gold")],
        default="bronze",
        help_text="Current loyalty tier",
    )
    # Referral system
    referral_code = models.CharField(max_length=12, unique=True, blank=True, null=True, help_text="Unique referral code")
    referred_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="referrals", help_text="User who referred this customer"
    )

    class Meta:
        ordering = ["-date_joined"]
        verbose_name = "user"
        verbose_name_plural = "users"

    def __str__(self) -> str:
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    # ---- role helpers -----------------------------------------------------
    @property
    def is_customer(self) -> bool:
        return self.role == self.Roles.CUSTOMER

    @property
    def is_rider(self) -> bool:
        return self.role == self.Roles.RIDER

    @property
    def is_kitchen_staff(self) -> bool:
        return self.role in {self.Roles.KITCHEN, self.Roles.ADMIN, self.Roles.SUPERADMIN}

    @property
    def is_management(self) -> bool:
        """Administrator / Super Administrator."""
        return self.role in {self.Roles.ADMIN, self.Roles.SUPERADMIN}

    @property
    def is_superadmin(self) -> bool:
        return self.role == self.Roles.SUPERADMIN

    @property
    def initials(self) -> str:
        source = (self.get_full_name() or self.username).split()
        return "".join(part[0] for part in source[:2]).upper() or "U"

    def save(self, *args, **kwargs):
        # Superusers always hold the Super Administrator role.
        if self.is_superuser:
            self.role = self.Roles.SUPERADMIN
        # Auto-calculate loyalty level from points
        if self.loyalty_points >= 1500:
            self.loyalty_level = "gold"
        elif self.loyalty_points >= 500:
            self.loyalty_level = "silver"
        else:
            self.loyalty_level = "bronze"
        # Auto-generate referral code if not set
        if not self.referral_code:
            import string, random
            self.referral_code = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
        super().save(*args, **kwargs)

    @property
    def loyalty_level_display(self) -> str:
        return {
            "bronze": "Bronze",
            "silver": "Silver",
            "gold": "Gold",
        }.get(self.loyalty_level, "Bronze")

    @property
    def referral_url(self) -> str:
        """Return the full referral URL for this user."""
        from django.urls import reverse
        return f"{reverse('catalog:home')}?ref={self.referral_code}"

    @property
    def points_to_next_level(self) -> int:
        thresholds = {"bronze": 500, "silver": 1500, "gold": None}
        next_threshold = thresholds.get(self.loyalty_level)
        if next_threshold is None:
            return 0
        return max(next_threshold - self.loyalty_points, 0)

    def add_loyalty_points(self, points: int):
        """Add loyalty points and recalculate level."""
        self.loyalty_points += points
        self.save(update_fields=["loyalty_points", "loyalty_level"])


class CustomerAddress(models.Model):
    """Saved delivery addresses for customers (address book)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses"
    )
    label = models.CharField(max_length=50, blank=True, help_text="e.g. Home, Office")
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15)
    address = models.CharField(max_length=255)
    is_default = models.BooleanField(default=False)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        verbose_name = "delivery address"
        verbose_name_plural = "delivery addresses"

    def __str__(self) -> str:
        return f"{self.label or self.address[:30]} — {self.user}"

    def save(self, *args, **kwargs):
        # Only one default address per user.
        if self.is_default:
            CustomerAddress.objects.filter(user=self.user, is_default=True).exclude(
                pk=self.pk
            ).update(is_default=False)
        super().save(*args, **kwargs)
