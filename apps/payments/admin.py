from django.contrib import admin

from .models import Payment, PaymentLog


class PaymentLogInline(admin.TabularInline):
    model = PaymentLog
    extra = 0
    readonly_fields = ("event_type", "payload", "remarks", "created_at")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("booking", "provider", "amount", "status", "payment_reference", "paid_at")
    list_filter = ("provider", "status", "paid_at")
    search_fields = ("booking__booking_code", "payment_reference", "transaction_id", "pidx")
    inlines = [PaymentLogInline]


@admin.register(PaymentLog)
class PaymentLogAdmin(admin.ModelAdmin):
    list_display = ("payment", "event_type", "created_at")
    search_fields = ("payment__booking__booking_code", "event_type", "remarks")
