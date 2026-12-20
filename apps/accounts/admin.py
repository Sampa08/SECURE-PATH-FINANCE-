from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, OTPCode, NRCDocument


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("phone", "full_name", "role", "is_phone_verified", "is_nrc_verified", "date_joined")
    list_filter = ("role", "is_phone_verified", "is_nrc_verified", "is_active")
    search_fields = ("phone", "full_name", "nrc_number")
    ordering = ("-date_joined",)

    fieldsets = (
        (None, {"fields": ("phone", "password")}),
        ("Personal Info", {"fields": ("full_name", "nrc_number")}),
        ("Role & Status", {"fields": ("role", "is_phone_verified", "is_nrc_verified", "is_active")}),
        ("Permissions", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("phone", "full_name", "role", "password1", "password2"),
        }),
    )


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ("user", "code", "created_at", "expires_at", "is_used")
    list_filter = ("is_used",)
    search_fields = ("user__phone",)
    readonly_fields = ("code", "created_at", "expires_at")


@admin.register(NRCDocument)
class NRCDocumentAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "submitted_at", "verified_by")
    list_filter = ("status",)
    search_fields = ("user__phone", "user__full_name")
