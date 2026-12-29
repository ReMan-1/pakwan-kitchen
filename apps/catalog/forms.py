"""Catalog forms: review + contact submission (all validated server-side)."""
from django import forms

from .models import ContactMessage, Review

RATING_CHOICES = [(i, "★" * i) for i in range(5, 0, -1)]


class ReviewForm(forms.ModelForm):
    rating = forms.ChoiceField(choices=RATING_CHOICES, widget=forms.RadioSelect)

    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {
            "comment": forms.Textarea(
                attrs={"rows": 3, "placeholder": "What did you think of this dish?", "maxlength": 1000}
            )
        }

    def clean_rating(self):
        try:
            rating = int(self.cleaned_data["rating"])
        except (TypeError, ValueError):
            raise forms.ValidationError("Choose a star rating.")
        if not 1 <= rating <= 5:
            raise forms.ValidationError("Rating must be between 1 and 5 stars.")
        return rating


class ContactForm(forms.ModelForm):
    name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "Your name", "autocomplete": "name"}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"placeholder": "you@example.com", "autocomplete": "email"})
    )
    phone = forms.CharField(
        max_length=15,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "98XXXXXXXX", "inputmode": "tel"}),
    )
    subject = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "What is it about? (optional)"}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "How can we help?"})
    )

    class Meta:
        model = ContactMessage
        fields = ("name", "email", "phone", "subject", "message")

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not phone.replace(" ", "").replace("-", "").isdigit():
            raise forms.ValidationError("Enter a valid phone number, digits only.")
        return phone
