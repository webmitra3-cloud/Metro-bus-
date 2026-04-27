from django.db import models

from apps.core.models import TimestampedModel


class TicketStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    USED = "used", "Used"
    CANCELLED = "cancelled", "Cancelled"


class Ticket(TimestampedModel):
    booking = models.OneToOneField("bookings.Booking", on_delete=models.CASCADE, related_name="ticket")
    ticket_number = models.CharField(max_length=30, unique=True)
    qr_data = models.TextField(blank=True)
    issued_at = models.DateTimeField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=TicketStatus.choices, default=TicketStatus.ACTIVE)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.ticket_number


class Invoice(TimestampedModel):
    booking = models.OneToOneField("bookings.Booking", on_delete=models.CASCADE, related_name="invoice")
    invoice_number = models.CharField(max_length=30, unique=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    generated_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.invoice_number
