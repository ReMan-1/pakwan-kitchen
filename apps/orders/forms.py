"""Checkout form — validated fully on the server."""
from django import forms
from django.core.validators import RegexValidator

from .models import DeliverySlot, Order, Payment
from . import payments

PHONE_VALIDATOR = RegexValidator(
    regex=r"^[\d\s\+\-]{6,15}$", message="Enter a valid phone number (6–15 digits)."
)


class CheckoutForm(forms.Form):
    order_type = forms.ChoiceField(
        choices=Order.OrderType.choices,
        initial=Order.OrderType.DELIVERY,
        widget=forms.RadioSelect(attrs={"class": "choice-input"}),
    )
    customer_name = forms.CharField(max_length=120)
    phone = forms.CharField(max_length=15, validators=[PHONE_VALIDATOR])
    delivery_address = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Ward, street, landmark, Kathmandu"}),
    )
    slot = forms.ModelChoiceField(
        queryset=DeliverySlot.objects.none(),
        required=False,
        empty_label="— choose a delivery window —",
    )
    payment_method = forms.ChoiceField(
        choices=Payment.Method.choices,
        initial=Payment.Method.COD,
        widget=forms.RadioSelect(attrs={"class": "choice-input"}),
    )
    notes = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Extra spicy, ring the bell…"}),
    )
    save_details = forms.BooleanField(required=False, initial=True)

    def __init__(self, *args, slot_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if slot_queryset is not None:
            self.fields["slot"].queryset = slot_queryset

    def clean(self):
        cleaned = super().clean()
        order_type = cleaned.get("order_type")
        method = cleaned.get("payment_method")

        if order_type == Order.OrderType.DELIVERY:
            if not (cleaned.get("delivery_address") or "").strip():
                self.add_error("delivery_address", "A delivery address is required.")
            if not cleaned.get("slot"):
                self.add_error("slot", "Please choose a delivery window.")
        elif order_type == Order.OrderType.PICKUP:
            cleaned["delivery_address"] = ""
            cleaned["slot"] = None

        # Online methods only appear usable when real merchant keys exist.
        if method == Payment.Method.ESEWA and not payments.esewa_configured():
            self.add_error(
                "payment_method",
                "eSewa is not configured on this deployment — please choose Cash on Delivery.",
            )
        if method == Payment.Method.KHALTI and not payments.khalti_configured():
            self.add_error(
                "payment_method",
                "Khalti is not configured on this deployment — please choose Cash on Delivery.",
            )

        name = (cleaned.get("customer_name") or "").strip()
        if len(name) < 2:
            self.add_error("customer_name", "Please enter the full name for the order.")
        return cleaned
