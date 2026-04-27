from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TimestampedModel


class Passenger(TimestampedModel):
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    gender = models.CharField(max_length=10, blank=True)
    id_type = models.CharField(max_length=50, blank=True)
    id_number = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name


class BookingStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING = "pending", "Pending Payment"
    CONFIRMED = "confirmed", "Confirmed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"
    EXPIRED = "expired", "Expired"


class Booking(TimestampedModel):
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="bookings")
    trip = models.ForeignKey("operations.Trip", on_delete=models.PROTECT, related_name="bookings")
    booking_code = models.CharField(max_length=30, unique=True)
    status = models.CharField(max_length=20, choices=BookingStatus.choices, default=BookingStatus.DRAFT)
    contact_name = models.CharField(max_length=150)
    contact_phone = models.CharField(max_length=20)
    contact_email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    subtotal_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    expires_at = models.DateTimeField(blank=True, null=True)
    confirmed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.booking_code


class BookingSeat(TimestampedModel):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="seats")
    trip = models.ForeignKey("operations.Trip", on_delete=models.PROTECT, related_name="booked_seats")
    passenger = models.ForeignKey(
        Passenger,
        on_delete=models.SET_NULL,
        related_name="booking_seats",
        blank=True,
        null=True,
    )
    seat_number = models.CharField(max_length=20)
    seat_fare = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["seat_number"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "seat_number"], name="unique_trip_seat_booking")
        ]

    def clean(self):
        if self.booking_id and self.trip_id and self.booking.trip_id != self.trip_id:
            raise ValidationError("Booked seat trip must match the booking trip.")

    def save(self, *args, **kwargs):
        if self.booking_id:
            self.trip_id = self.booking.trip_id
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.booking.booking_code} - {self.seat_number}"


class SeatHold(TimestampedModel):
    trip = models.ForeignKey("operations.Trip", on_delete=models.CASCADE, related_name="seat_holds")
    seat_number = models.CharField(max_length=20)
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="seat_holds",
        blank=True,
        null=True,
    )
    session_key = models.CharField(max_length=100, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["expires_at"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "seat_number"], name="unique_trip_seat_hold")
        ]

    def __str__(self) -> str:
        return f"{self.trip} - {self.seat_number}"
