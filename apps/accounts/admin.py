from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class PakwanUserAdmin(BaseUserAdmin):
    """Django admin for the custom user — adds role, phone and address."""

    list_display = ("username", "email", "first_name", "last_name", "role", "is_active", "date_joined")
    list_filter = ("role", "is_active") + BaseUserAdmin.list_filter
    search_fields = ("username", "email", "first_name", "last_name", "phone")
    ordering = ("-date_joined",)
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Pakwan profile", {"fields": ("role", "phone", "address")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Pakwan profile", {"fields": ("email", "role", "phone", "address")}),
    )
