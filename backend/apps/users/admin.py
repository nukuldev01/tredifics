from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Address, EmailOTP, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("email", "username", "first_name", "last_name", "country", "is_staff")
    search_fields = ("email", "username", "first_name", "last_name")
    list_filter = ("is_staff", "is_active", "country")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Tredific", {"fields": ("phone", "country", "marketing_opt_in")}),
    )


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("full_name", "city", "country", "is_default", "user")
    search_fields = ("full_name", "city", "user__email")
    list_filter = ("country", "is_default")


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    # Login codes are secrets: staff can see that a code was sent/used,
    # never the code itself.
    list_display = ("email", "consumed", "expires_at", "created_at")
    fields = ("email", "consumed", "expires_at", "created_at")
    readonly_fields = fields
    search_fields = ("email",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
