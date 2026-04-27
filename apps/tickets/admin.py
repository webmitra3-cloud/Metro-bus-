from django.contrib import admin

from .models import Invoice, Ticket


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_number", "booking", "status", "issued_at")
    list_filter = ("status", "issued_at")
    search_fields = ("ticket_number", "booking__booking_code")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "booking", "total", "generated_at")
    search_fields = ("invoice_number", "booking__booking_code")
