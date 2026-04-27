from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.bookings.models import BookingStatus
from apps.payments.models import PaymentStatus

from .models import TripStatus


@transaction.atomic
def start_trip_and_notify_passengers(trip, driver):
    if trip.status not in {TripStatus.OPEN, TripStatus.FULL, TripStatus.SCHEDULED}:
        return 0

    trip.status = TripStatus.DEPARTED
    trip.started_at = timezone.now()
    trip.started_by_driver = driver
    trip.save(update_fields=["status", "started_at", "started_by_driver", "updated_at"])

    notified = 0
    bookings = (
        trip.bookings.select_related("user")
        .prefetch_related("seats")
        .filter(status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED])
        .order_by("created_at")
    )
    for booking in bookings:
        recipient = booking.contact_email or booking.user.email
        if not recipient:
            continue
        payment_status = getattr(getattr(booking, "payment", None), "get_status_display", lambda: "Pending")()
        seat_numbers = ", ".join(booking.seats.order_by("seat_number").values_list("seat_number", flat=True))
        message = render_to_string(
            "emails/trip_departure_notification.txt",
            {
                "booking": booking,
                "trip": trip,
                "driver": driver,
                "seat_numbers": seat_numbers,
                "payment_status": payment_status,
                "website_url": settings.KHALTI_CONFIG.get("website_url") or "",
            },
        )
        send_mail(
            subject=f"Metro Bus trip update: {trip.route} is now departing",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
        notified += 1
    return notified
