"""Forms used by the kitchen queue and the management console."""
from datetime import date
from decimal import Decimal

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import MinValueValidator

from apps.accounts.models import User
from apps.catalog.models import Brand, Product
from apps.inventory.models import Ingredient
from apps.orders.models import DeliverySlot, Promotion

STAFF_ROLE_CHOICES = [
    (User.Roles.KITCHEN, "Kitchen Staff"),
    (User.Roles.RIDER, "Rider"),
    (User.Roles.ADMIN, "Administrator"),
    (User.Roles.SUPERADMIN, "Super Administrator"),
]


class BrandForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = ("name", "slug", "tagline", "description", "image_url", "accent_color", "is_active", "sort_order")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "image_url": forms.URLInput(attrs={"placeholder": "https://images.pexels.com/..."}),
        }


class ProductForm(forms.ModelForm):
    option_groups = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Customisation groups",
    )

    class Meta:
        model = Product
        fields = (
            "brand", "category", "name", "slug", "description", "price", "image_url",
            "prep_minutes", "is_veg", "is_available", "is_featured",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "image_url": forms.URLInput(attrs={"placeholder": "https://images.pexels.com/..."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.catalog.models import OptionGroup

        self.fields["option_groups"].queryset = OptionGroup.objects.all()


class PromotionForm(forms.ModelForm):
    valid_from = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}),
        initial=date.today(),
    )
    valid_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    class Meta:
        model = Promotion
        fields = (
            "code", "name", "description", "discount_type", "discount_value",
            "min_subtotal", "max_discount", "free_delivery", "usage_limit",
            "valid_from", "valid_to", "is_active",
        )
        widgets = {"description": forms.TextInput()}

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class IngredientForm(forms.ModelForm):
    class Meta:
        model = Ingredient
        fields = ("name", "unit", "current_stock", "reorder_level", "cost_per_unit")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("current_stock", 0) < 0 or cleaned.get("reorder_level", 0) < 0:
            self.add_error("current_stock", "Stock levels cannot be negative.")
        return cleaned


class RestockForm(forms.Form):
    quantity = forms.DecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=Decimal("0.001"),
        help_text="Amount to add, in the ingredient's own unit.",
    )


class SlotForm(forms.ModelForm):
    class Meta:
        model = DeliverySlot
        fields = ("date", "start_time", "end_time", "capacity")
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_time")
        end = cleaned.get("end_time")
        if start and end and end <= start:
            self.add_error("end_time", "End time must be after the start time.")
        return cleaned


class StaffForm(UserCreationForm):
    role = forms.ChoiceField(choices=STAFF_ROLE_CHOICES, initial=User.Roles.KITCHEN)
    email = forms.EmailField()
    phone = forms.CharField(max_length=15, required=False)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "first_name", "last_name", "phone")

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already exists with this email address.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data.get("phone", "")
        if commit:
            user.save()
        return user


class DateRangeForm(forms.Form):
    date_from = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
