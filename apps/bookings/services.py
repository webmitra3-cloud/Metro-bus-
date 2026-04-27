from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.operations.models import Trip

from .models import BookingStatus, SeatHold

HOLD_DURATION_MINUTES = 10
SESSION_NAMESPACE = "metro_bus_booking_flow"


def ensure_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _request_hold_filter(request):
    session_key = ensure_session_key(request)
    if request.user.is_authenticated:
        return Q(user=request.user) | Q(session_key=session_key)
    return Q(session_key=session_key)


def cleanup_expired_holds():
    SeatHold.objects.filter(expires_at__lte=timezone.now()).delete()


def build_seat_layout(trip: Trip):
    template = trip.bus.seat_layout_template
    if template and template.layout_json:
        return template.layout_json

    total_seats = trip.bus.total_seats
    rows = (total_seats + 3) // 4
    seat_rows = []
    seat_no = 1
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for row_index in range(rows):
        row_label = alphabet[row_index]
        row = []
        for col_index in range(4):
            if seat_no <= total_seats:
                row.append(f"{row_label}{col_index + 1}")
                seat_no += 1
            else:
                row.append("")
        seat_rows.append(row)
    return {"rows": seat_rows}


def valid_seat_numbers(trip: Trip) -> set[str]:
    layout = build_seat_layout(trip)
    return {seat for row in layout.get("rows", []) for seat in row if seat}


def get_active_holds_for_trip(request, trip: Trip):
    cleanup_expired_holds()
    return SeatHold.objects.filter(trip=trip, expires_at__gt=timezone.now()).filter(_request_hold_filter(request))


def get_active_held_seat_numbers(request, trip: Trip) -> list[str]:
    return list(
        get_active_holds_for_trip(request, trip).order_by("seat_number").values_list("seat_number", flat=True)
    )


def get_hold_expiry(request, trip: Trip):
    active_hold = get_active_holds_for_trip(request, trip).order_by("expires_at").first()
    return active_hold.expires_at if active_hold else None


def hold_selected_seats(request, trip: Trip, selected_seats: list[str]):
    cleanup_expired_holds()
    selected = sorted({seat.strip().upper() for seat in selected_seats if seat.strip()})
    if not selected:
        raise ValidationError("Select at least one seat to continue.")

    valid_seats = valid_seat_numbers(trip)
    invalid = [seat for seat in selected if seat not in valid_seats]
    if invalid:
        raise ValidationError(f"Invalid seat selection: {', '.join(invalid)}.")

    booked_statuses = [BookingStatus.PENDING, BookingStatus.CONFIRMED]
    booked = set(
        trip.booked_seats.filter(booking__status__in=booked_statuses).values_list("seat_number", flat=True)
    )
    conflicts = booked.intersection(selected)
    if conflicts:
        raise ValidationError(f"Seat(s) already booked: {', '.join(sorted(conflicts))}.")

    foreign_holds = SeatHold.objects.filter(
        trip=trip,
        seat_number__in=selected,
        expires_at__gt=timezone.now(),
    ).exclude(_request_hold_filter(request))
    if foreign_holds.exists():
        conflicting = ", ".join(sorted(foreign_holds.values_list("seat_number", flat=True)))
        raise ValidationError(f"Seat(s) temporarily held by another booking: {conflicting}.")

    expires_at = timezone.now() + timedelta(minutes=HOLD_DURATION_MINUTES)
    session_key = ensure_session_key(request)

    with transaction.atomic():
        SeatHold.objects.filter(trip=trip).filter(_request_hold_filter(request)).exclude(seat_number__in=selected).delete()
        for seat in selected:
            SeatHold.objects.update_or_create(
                trip=trip,
                seat_number=seat,
                defaults={
                    "user": request.user if request.user.is_authenticated else None,
                    "session_key": session_key,
                    "expires_at": expires_at,
                },
            )
    return selected, expires_at


def release_holds(request, trip: Trip):
    SeatHold.objects.filter(trip=trip).filter(_request_hold_filter(request)).delete()


def get_trip_flow_session(request, trip_id: int) -> dict:
    flow = request.session.get(SESSION_NAMESPACE, {})
    return flow.get(str(trip_id), {})


def update_trip_flow_session(request, trip_id: int, payload: dict):
    flow = request.session.get(SESSION_NAMESPACE, {})
    trip_key = str(trip_id)
    trip_data = flow.get(trip_key, {})
    trip_data.update(payload)
    flow[trip_key] = trip_data
    request.session[SESSION_NAMESPACE] = flow
    request.session.modified = True


def clear_trip_flow_session(request, trip_id: int):
    flow = request.session.get(SESSION_NAMESPACE, {})
    flow.pop(str(trip_id), None)
    request.session[SESSION_NAMESPACE] = flow
    request.session.modified = True


def refresh_trip_available_seats(trip: Trip):
    reserved_count = trip.booked_seats.filter(
        booking__status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED]
    ).count()
    trip.available_seats_cache = max(trip.bus.total_seats - reserved_count, 0)
    trip.save(update_fields=["available_seats_cache", "updated_at"])
    return trip.available_seats_cache
