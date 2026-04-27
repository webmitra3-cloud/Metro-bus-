from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User, UserProfile


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "is_verified", "is_staff")
    list_filter = ("role", "is_verified", "is_staff", "is_superuser", "is_active")
    search_fields = ("username", "email", "first_name", "last_name", "phone")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Metro Bus", {"fields": ("phone", "role", "is_verified", "address")}),
    )


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "full_name", "gender", "emergency_contact_phone", "updated_at")
    search_fields = ("user__username", "full_name", "emergency_contact_name", "emergency_contact_phone")
    list_filter = ("gender",)
