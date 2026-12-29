"""Authentication and profile forms for PAKWAN."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.contrib.auth.password_validation import validate_password

from .models import CustomerAddress, User


class PakwanAuthForm(AuthenticationForm):
    """Login form with friendly labels and orange-styled widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"placeholder": "your.username", "autofocus": True, "autocomplete": "username"}
        )
        self.fields["password"].widget.attrs.update(
            {"placeholder": "••••••••", "autocomplete": "current-password"}
        )


class RegisterForm(UserCreationForm):
    """Customer self-registration. Every new signup is a Customer."""

    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(attrs={"placeholder": "you@example.com", "autocomplete": "email"}),
    )
    first_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Ram", "autocomplete": "given-name"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Shrestha", "autocomplete": "family-name"}),
    )
    phone = forms.CharField(
        max_length=15,
        required=False,
        widget=forms.TextInput(
            attrs={"placeholder": "98XXXXXXXX", "autocomplete": "tel", "inputmode": "tel"}
        ),
    )
    address = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(
            attrs={"placeholder": "Ward, street, landmark", "autocomplete": "street-address"}
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "first_name", "last_name", "phone", "address")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already exists with this email address.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not phone.replace(" ", "").replace("-", "").isdigit():
            raise forms.ValidationError("Enter a valid phone number, digits only.")
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"].strip().lower()
        user.role = User.Roles.CUSTOMER
        if commit:
            user.save()
        return user


class ChangePasswordForm(forms.Form):
    """Change password on the profile page — validates current password and runs
    Django's built-in password validators on the new password."""
    current_password = forms.CharField(
        label="Current password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "autofocus": True}),
    )
    new_password1 = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        validators=[validate_password],
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        password = self.cleaned_data.get("current_password")
        if password and not self.user.check_password(password):
            raise forms.ValidationError("Your current password is incorrect.")
        return password

    def clean_new_password2(self):
        p1 = self.cleaned_data.get("new_password1")
        p2 = self.cleaned_data.get("new_password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("The two password fields didn't match.")
        return p2

    def save(self):
        self.user.set_password(self.cleaned_data["new_password1"])
        self.user.save()
        return self.user



class ProfileForm(forms.ModelForm):
    """Customer profile page — contact details and profile picture."""

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "phone",
            "address",
            "profile_picture",
        )
        widgets = {
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "profile_picture": forms.ClearableFileInput(
                attrs={"accept": "image/*"}
            ),
        }

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not phone.replace(" ", "").replace("-", "").isdigit():
            raise forms.ValidationError("Enter a valid phone number, digits only.")
        return phone


class PakwanPasswordResetForm(PasswordResetForm):
    """Password-reset request form, styled for the storefront."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update(
            {
                "placeholder": "you@example.com",
                "autofocus": True,
                "autocomplete": "email",
                "inputmode": "email",
            }
        )


class PakwanSetPasswordForm(SetPasswordForm):
    """Choose a new password after following an emailed reset link."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].widget.attrs.update(
            {"placeholder": "New password", "autocomplete": "new-password", "autofocus": True}
        )
        self.fields["new_password2"].widget.attrs.update(
            {"placeholder": "Repeat new password", "autocomplete": "new-password"}
        )


class CustomerAddressForm(forms.ModelForm):
    """Form for creating/editing a saved delivery address."""

    class Meta:
        model = CustomerAddress
        fields = ("label", "name", "phone", "address", "is_default")
        widgets = {
            "label": forms.TextInput(attrs={"placeholder": "e.g. Home, Office"}),
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "address": forms.Textarea(
                attrs={"rows": 2, "placeholder": "Ward, street, landmark, city", "autocomplete": "street-address"}
            ),
            "is_default": forms.CheckboxInput(),
        }

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not phone.replace(" ", "").replace("-", "").isdigit():
            raise forms.ValidationError("Enter a valid phone number, digits only.")
        return phone
