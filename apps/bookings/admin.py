from django.contrib import admin

from .models import Booking, BookingSeat, Passenger, SeatHold


class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone", "email", "id_type", "updated_at")
    search_fields = ("full_name", "phone", "email", "id_number")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booking_code", "user", "trip", "status", "total_amount", "created_at")
    list_filter = ("status", "trip__travel_date")
    search_fields = ("booking_code", "user__username", "contact_name", "contact_phone")
    inlines = [BookingSeatInline]


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ("booking", "trip", "seat_number", "seat_fare", "passenger")
    list_filter = ("trip__travel_date",)
    search_fields = ("booking__booking_code", "seat_number", "passenger__full_name")


@admin.register(SeatHold)
class SeatHoldAdmin(admin.ModelAdmin):
    list_display = ("trip", "seat_number", "user", "session_key", "expires_at")
    list_filter = ("trip__travel_date",)
    search_fields = ("trip__route__source_city", "trip__route__destination_city", "seat_number", "session_key")
