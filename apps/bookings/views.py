from datetime import time

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import redirect
from django.utils import timezone
from django.views.generic import DetailView, TemplateView

from apps.operations.models import Trip, TripStatus

from .forms import BookingContactForm, PassengerFormSet, TripSearchForm
from .models import Booking, BookingSeat, BookingStatus, Passenger, SeatHold
from .services import (
    build_seat_layout,
    clear_trip_flow_session,
    get_active_held_seat_numbers,
    get_hold_expiry,
    get_trip_flow_session,
    hold_selected_seats,
    refresh_trip_available_seats,
    release_holds,
    update_trip_flow_session,
)
from .utils import generate_booking_code

CITY_COORDINATES = {
    "Kathmandu": {"lat": 27.7172, "lng": 85.3240},
    "Pokhara": {"lat": 28.2096, "lng": 83.9856},
    "Chitwan": {"lat": 27.5291, "lng": 84.3542},
    "Butwal": {"lat": 27.7006, "lng": 83.4484},
    "Biratnagar": {"lat": 26.4525, "lng": 87.2718},
}


class SearchResultsView(TemplateView):
    template_name = "frontend/bookings/search_results.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = TripSearchForm(self.request.GET or None)
        trips = (
            Trip.objects.select_related("route", "bus", "bus__bus_type", "schedule", "schedule__boarding_point", "schedule__dropping_point")
            .prefetch_related("bus__amenities")
            .filter(status__in=[TripStatus.OPEN, TripStatus.SCHEDULED], travel_date__gte=timezone.localdate())
            .annotate(booked_count=Count("booked_seats"))
        )

        if form.is_valid():
            source = form.cleaned_data.get("source")
            destination = form.cleaned_data.get("destination")
            travel_date = form.cleaned_data.get("travel_date")
            bus_type = form.cleaned_data.get("bus_type")
            departure_window = form.cleaned_data.get("departure_window")

            if source:
                trips = trips.filter(route__source_city__iexact=source)
            if destination:
                trips = trips.filter(route__destination_city__iexact=destination)
            if travel_date:
                trips = trips.filter(travel_date=travel_date)
            if bus_type:
                trips = trips.filter(bus__bus_type=bus_type)
            if departure_window == "morning":
                trips = trips.filter(departure_datetime__time__gte=time(5, 0), departure_datetime__time__lt=time(12, 0))
            elif departure_window == "afternoon":
                trips = trips.filter(departure_datetime__time__gte=time(12, 0), departure_datetime__time__lt=time(17, 0))
            elif departure_window == "evening":
                trips = trips.filter(departure_datetime__time__gte=time(17, 0))

        ordered_trips = trips.order_by("travel_date", "departure_datetime")
        related_trips = Trip.objects.none()
        if form.is_valid() and not ordered_trips.exists():
            source = form.cleaned_data.get("source")
            destination = form.cleaned_data.get("destination")
            travel_date = form.cleaned_data.get("travel_date")
            related_filters = Q(status__in=[TripStatus.OPEN, TripStatus.SCHEDULED], travel_date__gte=timezone.localdate())
            if travel_date:
                related_filters &= Q(travel_date=travel_date)
            if source and destination:
                related_filters &= Q(route__source_city__iexact=source) | Q(route__destination_city__iexact=destination)
            elif source:
                related_filters &= Q(route__source_city__iexact=source) | Q(route__destination_city__iexact=source)
            elif destination:
                related_filters &= Q(route__source_city__iexact=destination) | Q(route__destination_city__iexact=destination)
            related_trips = (
                Trip.objects.select_related("route", "bus", "bus__bus_type")
                .prefetch_related("bus__amenities")
                .filter(related_filters)
                .order_by("travel_date", "departure_datetime")[:6]
            )

        context["form"] = form
        context["trips"] = ordered_trips
        context["related_trips"] = related_trips
        context["search_summary"] = {
            "source": form.cleaned_data.get("source") if form.is_valid() else "",
            "destination": form.cleaned_data.get("destination") if form.is_valid() else "",
            "travel_date": form.cleaned_data.get("travel_date") if form.is_valid() else "",
        }
        return context


class BusDetailView(DetailView):
    template_name = "frontend/bookings/bus_detail.html"
    model = Trip
    context_object_name = "trip"

    def get_queryset(self):
        return (
            Trip.objects.select_related(
                "route",
                "bus",
                "bus__bus_type",
                "schedule",
                "schedule__boarding_point",
                "schedule__dropping_point",
            )
            .prefetch_related("bus__amenities")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        source = self.object.route.source_city
        destination = self.object.route.destination_city
        context["map_points"] = {
            "source": {"name": source, **CITY_COORDINATES.get(source, {"lat": 27.7172, "lng": 85.3240})},
            "destination": {"name": destination, **CITY_COORDINATES.get(destination, {"lat": 28.2096, "lng": 83.9856})},
            "boarding": self.object.schedule.boarding_point.name if self.object.schedule.boarding_point else source,
            "dropping": self.object.schedule.dropping_point.name if self.object.schedule.dropping_point else destination,
        }
        return context


class SeatSelectionView(LoginRequiredMixin, DetailView):
    template_name = "frontend/bookings/seat_selection.html"
    model = Trip
    context_object_name = "trip"

    def get_queryset(self):
        return Trip.objects.select_related("route", "bus", "bus__bus_type", "schedule")

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        selected_seats = request.POST.getlist("selected_seats")
        try:
            chosen_seats, expires_at = hold_selected_seats(request, self.object, selected_seats)
        except ValidationError as exc:
            messages.error(request, str(exc))
            context = self.get_context_data(object=self.object)
            return self.render_to_response(context)

        update_trip_flow_session(
            request,
            self.object.pk,
            {
                "selected_seats": chosen_seats,
                "hold_expires_at": expires_at.isoformat(),
            },
        )
        messages.success(request, "Seats reserved temporarily. Complete passenger details before the hold expires.")
        return redirect("bookings:passenger_details", pk=self.object.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        trip = self.object
        seat_layout = build_seat_layout(trip)

        booked_statuses = [BookingStatus.PENDING, BookingStatus.CONFIRMED]
        booked_seats = set(
            BookingSeat.objects.filter(trip=trip, booking__status__in=booked_statuses).values_list("seat_number", flat=True)
        )
        held_seats = set(
            SeatHold.objects.filter(trip=trip, expires_at__gt=timezone.now()).exclude(user=self.request.user).values_list("seat_number", flat=True)
        )
        selected_seats = get_active_held_seat_numbers(self.request, trip)

        rendered_rows = []
        for row in seat_layout.get("rows", []):
            rendered_row = []
            for index, seat in enumerate(row):
                if not seat:
                    rendered_row.append({"type": "gap", "label": ""})
                    continue
                state = "available"
                if seat in booked_seats or seat in held_seats:
                    state = "booked"
                elif seat in selected_seats:
                    state = "selected"
                rendered_row.append({"type": "seat", "label": seat, "state": state})
                if index == 1:
                    rendered_row.append({"type": "gap", "label": ""})
            rendered_rows.append(rendered_row)

        selected_count = len(selected_seats)
        selected_total = trip.fare * selected_count if selected_count else trip.fare

        context["seat_rows"] = rendered_rows
        context["selected_seats"] = selected_seats
        context["selected_total"] = selected_total
        context["booked_seat_count"] = len(booked_seats)
        context["hold_expires_at"] = get_hold_expiry(self.request, trip)
        return context


class PassengerDetailsView(LoginRequiredMixin, TemplateView):
    template_name = "frontend/bookings/passenger_details.html"

    def dispatch(self, request, *args, **kwargs):
        self.trip = Trip.objects.select_related("route", "bus", "bus__bus_type", "schedule").get(pk=kwargs["pk"])
        self.selected_seats = get_active_held_seat_numbers(request, self.trip)
        if not self.selected_seats:
            messages.error(request, "Select seats first. Seat holds may have expired.")
            return redirect("bookings:seat_selection", pk=self.trip.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_initial_session_data(self):
        return get_trip_flow_session(self.request, self.trip.pk)

    def get_contact_form(self, data=None):
        session_data = self.get_initial_session_data()
        initial = session_data.get("contact", {})
        if self.request.user.is_authenticated and not initial:
            initial = {
                "contact_name": self.request.user.get_full_name() or self.request.user.username,
                "contact_phone": self.request.user.phone,
                "contact_email": self.request.user.email,
            }
        return BookingContactForm(data=data, initial=initial)

    def get_passenger_formset(self, data=None):
        session_data = self.get_initial_session_data()
        initial = session_data.get("passengers") or [
            {
                "full_name": self.request.user.get_full_name() or "",
                "phone": self.request.user.phone or "",
                "email": self.request.user.email or "",
            }
            for _ in self.selected_seats
        ]
        initial = initial[: len(self.selected_seats)]
        if len(initial) < len(self.selected_seats):
            initial += [{} for _ in range(len(self.selected_seats) - len(initial))]
        return PassengerFormSet(data=data, initial=initial)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["trip"] = self.trip
        context["selected_seats"] = self.selected_seats
        context["selected_total"] = self.trip.fare * len(self.selected_seats)
        context["contact_form"] = kwargs.get("contact_form") or self.get_contact_form()
        context["passenger_formset"] = kwargs.get("passenger_formset") or self.get_passenger_formset()
        context["seat_passenger_pairs"] = list(zip(self.selected_seats, context["passenger_formset"]))
        context["hold_expires_at"] = get_hold_expiry(self.request, self.trip)
        return context

    def post(self, request, *args, **kwargs):
        contact_form = self.get_contact_form(data=request.POST)
        passenger_formset = self.get_passenger_formset(data=request.POST)
        if contact_form.is_valid() and passenger_formset.is_valid():
            update_trip_flow_session(
                request,
                self.trip.pk,
                {
                    "contact": contact_form.cleaned_data,
                    "passengers": passenger_formset.cleaned_data,
                    "selected_seats": self.selected_seats,
                },
            )
            messages.success(request, "Passenger details saved. Review the booking summary next.")
            return redirect("bookings:booking_summary", pk=self.trip.pk)
        return self.render_to_response(
            self.get_context_data(contact_form=contact_form, passenger_formset=passenger_formset)
        )


class BookingSummaryView(LoginRequiredMixin, TemplateView):
    template_name = "frontend/bookings/booking_summary.html"

    def dispatch(self, request, *args, **kwargs):
        self.trip = Trip.objects.select_related("route", "bus", "bus__bus_type", "schedule").get(pk=kwargs["pk"])
        self.flow_data = get_trip_flow_session(request, self.trip.pk)
        self.selected_seats = get_active_held_seat_numbers(request, self.trip)
        if not self.selected_seats:
            messages.error(request, "Seat hold expired or not found. Select seats again.")
            clear_trip_flow_session(request, self.trip.pk)
            return redirect("bookings:seat_selection", pk=self.trip.pk)
        if not self.flow_data.get("passengers") or not self.flow_data.get("contact"):
            messages.error(request, "Complete passenger details before reviewing the summary.")
            return redirect("bookings:passenger_details", pk=self.trip.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        subtotal = self.trip.fare * len(self.selected_seats)
        context["trip"] = self.trip
        context["selected_seats"] = self.selected_seats
        context["contact"] = self.flow_data["contact"]
        context["passengers"] = list(zip(self.selected_seats, self.flow_data["passengers"]))
        context["subtotal"] = subtotal
        context["discount"] = 0
        context["tax_amount"] = 0
        context["total"] = subtotal
        context["hold_expires_at"] = get_hold_expiry(self.request, self.trip)
        return context

    def post(self, request, *args, **kwargs):
        existing_code = self.flow_data.get("booking_code")
        if existing_code:
            return redirect("bookings:booking_success", booking_code=existing_code)

        with transaction.atomic():
            booking = Booking.objects.create(
                user=request.user,
                trip=self.trip,
                booking_code=generate_booking_code(),
                status=BookingStatus.PENDING,
                contact_name=self.flow_data["contact"]["contact_name"],
                contact_phone=self.flow_data["contact"]["contact_phone"],
                contact_email=self.flow_data["contact"].get("contact_email", ""),
                notes=self.flow_data["contact"].get("notes", ""),
                subtotal_amount=self.trip.fare * len(self.selected_seats),
                discount_amount=0,
                tax_amount=0,
                total_amount=self.trip.fare * len(self.selected_seats),
                expires_at=get_hold_expiry(request, self.trip),
            )

            for seat, passenger_data in zip(self.selected_seats, self.flow_data["passengers"]):
                passenger = Passenger.objects.create(
                    full_name=passenger_data["full_name"],
                    phone=passenger_data["phone"],
                    email=passenger_data.get("email", ""),
                    gender=passenger_data.get("gender", ""),
                    id_type=passenger_data.get("id_type", ""),
                    id_number=passenger_data.get("id_number", ""),
                )
                BookingSeat.objects.create(
                    booking=booking,
                    trip=self.trip,
                    passenger=passenger,
                    seat_number=seat,
                    seat_fare=self.trip.fare,
                )

            release_holds(request, self.trip)
            refresh_trip_available_seats(self.trip)

        update_trip_flow_session(request, self.trip.pk, {"booking_code": booking.booking_code})
        messages.success(request, "Booking created successfully. Payment integration comes next.")
        return redirect("bookings:booking_success", booking_code=booking.booking_code)


class BookingSuccessView(LoginRequiredMixin, DetailView):
    template_name = "frontend/bookings/booking_success.html"
    model = Booking
    slug_field = "booking_code"
    slug_url_kwarg = "booking_code"
    context_object_name = "booking"

    def get_queryset(self):
        queryset = Booking.objects.select_related(
            "trip",
            "trip__route",
            "trip__bus",
            "trip__bus__bus_type",
        ).prefetch_related("seats__passenger")
        if self.request.user.is_superuser or getattr(self.request.user, "role", "") in {"admin", "staff"}:
            return queryset
        return queryset.filter(user=self.request.user)
