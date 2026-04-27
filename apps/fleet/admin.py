from django.contrib import admin

from .models import Amenity, Bus, BusType, Driver, Helper, SeatLayoutTemplate


@admin.register(BusType)
class BusTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Amenity)
class AmenityAdmin(admin.ModelAdmin):
    list_display = ("name", "icon", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(SeatLayoutTemplate)
class SeatLayoutTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "rows", "columns", "total_seats", "has_upper_deck", "is_active")
    list_filter = ("has_upper_deck", "is_active")
    search_fields = ("name", "code")


@admin.register(Bus)
class BusAdmin(admin.ModelAdmin):
    list_display = ("bus_name", "bus_number", "bus_type", "total_seats", "status", "updated_at")
    list_filter = ("status", "bus_type")
    search_fields = ("bus_name", "bus_number", "registration_number")
    filter_horizontal = ("amenities",)


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "phone", "license_number", "years_of_experience", "status")
    list_filter = ("status",)
    search_fields = ("full_name", "phone", "license_number", "user__email", "user__username")


@admin.register(Helper)
class HelperAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("full_name", "phone")
