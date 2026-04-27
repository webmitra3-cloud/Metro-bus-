from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from apps.bookings.models import BookingStatus

from .models import Invoice, Ticket


def generate_ticket_number() -> str:
    return f"TKT-{get_random_string(10, allowed_chars='ABCDEFGHJKLMNPQRSTUVWXYZ23456789')}"


def generate_invoice_number() -> str:
    return f"INV-{get_random_string(10, allowed_chars='ABCDEFGHJKLMNPQRSTUVWXYZ23456789')}"


def build_qr_payload(booking) -> str:
    seat_list = ",".join(booking.seats.order_by("seat_number").values_list("seat_number", flat=True))
    return (
        f"booking={booking.booking_code};"
        f"route={booking.trip.route.source_city}-{booking.trip.route.destination_city};"
        f"date={booking.trip.travel_date.isoformat()};"
        f"seats={seat_list}"
    )


@transaction.atomic
def issue_documents_for_booking(booking):
    if booking.status != BookingStatus.CONFIRMED:
        return None, None

    ticket, ticket_created = Ticket.objects.get_or_create(
        booking=booking,
        defaults={
            "ticket_number": generate_ticket_number(),
            "qr_data": build_qr_payload(booking),
            "issued_at": timezone.now(),
        },
    )
    if not ticket.issued_at:
        ticket.issued_at = timezone.now()
        ticket.qr_data = ticket.qr_data or build_qr_payload(booking)
        ticket.save(update_fields=["issued_at", "qr_data", "updated_at"])

    invoice, invoice_created = Invoice.objects.get_or_create(
        booking=booking,
        defaults={
            "invoice_number": generate_invoice_number(),
            "subtotal": booking.subtotal_amount,
            "discount": booking.discount_amount,
            "tax_amount": booking.tax_amount,
            "total": booking.total_amount,
            "generated_at": timezone.now(),
        },
    )
    if not invoice.generated_at:
        invoice.generated_at = timezone.now()
        invoice.save(update_fields=["generated_at", "updated_at"])

    return ticket, invoice
