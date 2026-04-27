from django.conf import settings
from django.db.models import Count, F, FloatField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from apps.accounts.mixins import DriverRequiredMixin
from apps.bookings.models import Booking, BookingSeat, BookingStatus
from apps.core.models import ContactMessage
from apps.dashboard.mixins import DashboardAccessMixin
from apps.fleet.models import Bus, Driver, Helper
from apps.operations.services import start_trip_and_notify_passengers
from apps.operations.models import DriverHelperAssignment, Route, Schedule, Trip
from apps.payments.models import Payment, PaymentStatus
from apps.tickets.models import Ticket
from .forms import DriverHelperAssignmentForm

User = get_user_model()


class DashboardBaseView(DashboardAccessMixin):
    section_key = "overview"

    def get_dashboard_section_groups(self):
        return [
            {
                "label": "Overview",
                "sections": [
                    {"key": "overview", "label": "Dashboard", "url_name": "dashboard:home"},
                    {"key": "reports", "label": "Reports", "url_name": "dashboard:reports"},
                    {"key": "messages", "label": "Messages", "url_name": "dashboard:messages"},
                ],
            },
            {
                "label": "Operations",
                "sections": [
                    {"key": "trips", "label": "Trips", "url_name": "dashboard:trips"},
                    {"key": "assignments", "label": "Assignments", "url_name": "dashboard:assignments"},
                    {"key": "staff", "label": "Drivers & Helpers", "url_name": "dashboard:staff"},
                ],
            },
            {
                "label": "Commerce",
                "sections": [
                    {"key": "bookings", "label": "Bookings", "url_name": "dashboard:bookings"},
                    {"key": "payments", "label": "Payments", "url_name": "dashboard:payments"},
                ],
            },
            {
                "label": "Network",
                "sections": [
                    {"key": "buses", "label": "Buses", "url_name": "dashboard:buses"},
                    {"key": "routes", "label": "Routes", "url_name": "dashboard:routes"},
                ],
            },
        ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["dashboard_section_groups"] = self.get_dashboard_section_groups()
        context["active_dashboard_section"] = self.section_key
        context["dashboard_home_url"] = reverse("dashboard:home")
        context["dashboard_logo_label"] = "Admin Control"
        context["show_django_admin"] = True
        context["dashboard_user_label"] = self.request.user.get_full_name() or self.request.user.username
        context["dashboard_user_role"] = getattr(self.request.user, "role", "admin")
        return context


class DriverDashboardBaseView(DriverRequiredMixin):
    section_key = "driver_home"

    def get_driver(self):
        return self.request.user.driver_profile

    def get_dashboard_section_groups(self):
        return [
            {
                "label": "Driver Workspace",
                "sections": [
                    {"key": "driver_home", "label": "My Dashboard", "url_name": "dashboard:driver_home"},
                    {"key": "driver_trips", "label": "My Trips", "url_name": "dashboard:driver_home"},
                ],
            }
        ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["dashboard_section_groups"] = self.get_dashboard_section_groups()
        context["active_dashboard_section"] = self.section_key
        context["dashboard_home_url"] = reverse("dashboard:driver_home")
        context["dashboard_logo_label"] = "Driver Panel"
        context["show_django_admin"] = False
        context["driver_profile"] = self.get_driver()
        context["dashboard_user_label"] = self.request.user.get_full_name() or self.request.user.username
        context["dashboard_user_role"] = "driver"
        return context


class DashboardHomeView(DashboardBaseView, TemplateView):
    template_name = "dashboard/home.html"
    section_key = "overview"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        total_revenue = (
            Booking.objects.filter(status=BookingStatus.CONFIRMED).aggregate(total=Sum("total_amount"))["total"] or 0
        )
        bus_count = Bus.objects.count()
        route_count = Route.objects.count()
        trip_count = Trip.objects.count()
        assignment_count = DriverHelperAssignment.objects.count()
        khalti_ready = bool(settings.KHALTI_CONFIG.get("public_key") and settings.KHALTI_CONFIG.get("secret_key"))
        context["stats"] = [
            {"label": "Total Users", "value": User.objects.count()},
            {"label": "Total Buses", "value": bus_count},
            {"label": "Total Routes", "value": route_count},
            {"label": "Confirmed Revenue", "value": f"NPR {total_revenue}"},
        ]
        context["secondary_stats"] = [
            {"label": "Schedules", "value": Schedule.objects.count()},
            {"label": "Trips", "value": trip_count},
            {"label": "Bookings", "value": Booking.objects.count()},
            {"label": "Pending Payments", "value": Payment.objects.filter(status=PaymentStatus.PENDING).count()},
        ]
        context["booking_breakdown"] = Booking.objects.values("status").annotate(total=Count("id")).order_by("status")
        context["recent_bookings"] = Booking.objects.select_related("trip", "trip__route", "user").order_by("-created_at")[:6]
        context["recent_payments"] = Payment.objects.select_related("booking").order_by("-created_at")[:6]
        context["recent_messages"] = ContactMessage.objects.order_by("-created_at")[:5]
        context["fleet_overview"] = {
            "drivers": Driver.objects.count(),
            "helpers": Helper.objects.count(),
            "tickets": Ticket.objects.count(),
        }
        context["admin_actions"] = [
            {
                "title": "Create Trips",
                "description": "Add routes, schedules, and departure dates for passengers to book.",
                "url": reverse("dashboard:trips"),
                "label": "Open Trips",
            },
            {
                "title": "Assign Crew",
                "description": "Attach a driver and helper so operations are ready before departure.",
                "url": reverse("dashboard:assignments"),
                "label": "Manage Assignments",
            },
            {
                "title": "Review Bookings",
                "description": "Track pending and confirmed reservations from one screen.",
                "url": reverse("dashboard:bookings"),
                "label": "Open Bookings",
            },
            {
                "title": "Check Payments",
                "description": "Verify Khalti payment results and incomplete transactions.",
                "url": reverse("dashboard:payments"),
                "label": "Open Payments",
            },
        ]
        context["booking_setup_steps"] = [
            {
                "label": "Buses added",
                "value": bus_count,
                "status": "Ready" if bus_count else "Missing",
                "done": bool(bus_count),
            },
            {
                "label": "Routes added",
                "value": route_count,
                "status": "Ready" if route_count else "Missing",
                "done": bool(route_count),
            },
            {
                "label": "Trips available",
                "value": trip_count,
                "status": "Ready" if trip_count else "Missing",
                "done": bool(trip_count),
            },
            {
                "label": "Crew assigned",
                "value": assignment_count,
                "status": "Ready" if assignment_count else "Missing",
                "done": bool(assignment_count),
            },
            {
                "label": "Khalti configured",
                "value": "Yes" if khalti_ready else "No",
                "status": "Ready" if khalti_ready else "Action needed",
                "done": khalti_ready,
            },
        ]
        return context


class BusManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = Bus
    context_object_name = "items"
    paginate_by = 10
    section_key = "buses"

    def get_queryset(self):
        queryset = Bus.objects.select_related("bus_type").order_by("bus_name", "bus_number")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(bus_name__icontains=query)
                | Q(bus_number__icontains=query)
                | Q(bus_type__name__icontains=query)
                | Q(registration_number__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Bus Management"
        context["page_subtitle"] = "Monitor fleet inventory, seat capacity, and coach status."
        context["columns"] = ["Bus", "Type", "Seats", "Status"]
        context["rows"] = [
            [
                {"text": item.bus_name, "subtext": item.bus_number},
                item.bus_type.name,
                item.total_seats,
                {"text": item.get_status_display(), "badge": True},
            ]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search buses, numbers, or coach type"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Add Bus", "url": reverse("admin:fleet_bus_add"), "style": "primary"},
            {"label": "Open Django Admin", "url": reverse("admin:fleet_bus_changelist"), "style": "secondary"},
        ]
        return context


class RouteManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = Route
    context_object_name = "items"
    paginate_by = 10
    section_key = "routes"

    def get_queryset(self):
        queryset = Route.objects.order_by("source_city", "destination_city")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(source_city__icontains=query)
                | Q(destination_city__icontains=query)
                | Q(route_code__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Route Management"
        context["page_subtitle"] = "Review network coverage, route codes, and route health."
        context["columns"] = ["Route Code", "Source", "Destination", "Status"]
        context["rows"] = [
            [item.route_code, item.source_city, item.destination_city, {"text": item.get_status_display(), "badge": True}]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search routes or route codes"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Add Route", "url": reverse("admin:operations_route_add"), "style": "primary"},
            {"label": "Manage Routes", "url": reverse("admin:operations_route_changelist"), "style": "secondary"},
        ]
        return context


class TripManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = Trip
    context_object_name = "items"
    paginate_by = 10
    section_key = "trips"

    def get_queryset(self):
        queryset = Trip.objects.select_related("route", "bus").order_by("-travel_date", "departure_datetime")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(route__source_city__icontains=query)
                | Q(route__destination_city__icontains=query)
                | Q(bus__bus_name__icontains=query)
                | Q(status__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Trip Management"
        context["page_subtitle"] = "Track active departures, bus assignment, and seat availability."
        context["columns"] = ["Route", "Bus", "Travel Date", "Status", "Seats Left"]
        context["rows"] = [
            [
                str(item.route),
                item.bus.bus_name,
                item.travel_date.strftime("%Y-%m-%d"),
                {"text": item.get_status_display(), "badge": True},
                item.available_seats_cache,
            ]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search routes, buses, or trip status"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Create Trip", "url": reverse("admin:operations_trip_add"), "style": "primary"},
            {"label": "Manage Trips", "url": reverse("admin:operations_trip_changelist"), "style": "secondary"},
        ]
        return context


class BookingManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = Booking
    context_object_name = "items"
    paginate_by = 10
    section_key = "bookings"

    def get_queryset(self):
        queryset = Booking.objects.select_related("trip", "trip__route", "user").order_by("-created_at")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(booking_code__icontains=query)
                | Q(contact_name__icontains=query)
                | Q(contact_email__icontains=query)
                | Q(trip__route__source_city__icontains=query)
                | Q(trip__route__destination_city__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Booking Management"
        context["page_subtitle"] = "Audit reservation states, route demand, and customer activity."
        context["columns"] = ["Booking Code", "Passenger", "Route", "Status", "Total"]
        context["rows"] = [
            [
                {"text": item.booking_code, "subtext": item.created_at.strftime("%b %d, %Y")},
                item.contact_name,
                str(item.trip.route),
                {"text": item.get_status_display(), "badge": True},
                f"NPR {item.total_amount}",
            ]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search booking code, passenger, or route"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Open Bookings", "url": reverse("admin:bookings_booking_changelist"), "style": "secondary"},
        ]
        return context


class PaymentManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = Payment
    context_object_name = "items"
    paginate_by = 10
    section_key = "payments"

    def get_queryset(self):
        queryset = Payment.objects.select_related("booking").order_by("-created_at")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(booking__booking_code__icontains=query)
                | Q(payment_reference__icontains=query)
                | Q(transaction_id__icontains=query)
                | Q(status__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Payment Management"
        context["page_subtitle"] = "Inspect Khalti transactions, payment states, and booking linkage."
        context["columns"] = ["Booking", "Provider", "Status", "Amount", "Reference"]
        context["rows"] = [
            [
                {"text": item.booking.booking_code, "subtext": item.created_at.strftime("%b %d, %Y")},
                item.get_provider_display(),
                {"text": item.get_status_display(), "badge": True},
                f"NPR {item.amount}",
                item.payment_reference or "Pending",
            ]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search booking, reference, or payment status"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Open Payments", "url": reverse("admin:payments_payment_changelist"), "style": "secondary"},
        ]
        return context


class ContactMessageManagementView(DashboardBaseView, ListView):
    template_name = "dashboard/management_list.html"
    model = ContactMessage
    context_object_name = "items"
    paginate_by = 10
    section_key = "messages"

    def get_queryset(self):
        queryset = ContactMessage.objects.order_by("-created_at")
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(email__icontains=query)
                | Q(subject__icontains=query)
                | Q(status__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Contact Messages"
        context["page_subtitle"] = "Review incoming support and business queries from the public website."
        context["columns"] = ["Sender", "Subject", "Status", "Received"]
        context["rows"] = [
            [
                {"text": item.name, "subtext": item.email},
                item.subject,
                {"text": item.get_status_display(), "badge": True},
                item.created_at.strftime("%b %d, %Y"),
            ]
            for item in context["items"]
        ]
        context["search_placeholder"] = "Search sender, email, subject, or status"
        context["search_query"] = self.request.GET.get("q", "").strip()
        context["actions"] = [
            {"label": "Open Messages", "url": reverse("admin:core_contactmessage_changelist"), "style": "secondary"},
        ]
        return context


class StaffManagementView(DashboardBaseView, TemplateView):
    template_name = "dashboard/staff.html"
    section_key = "staff"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["driver_count"] = Driver.objects.count()
        context["helper_count"] = Helper.objects.count()
        context["recent_drivers"] = Driver.objects.order_by("-created_at")[:6]
        context["recent_helpers"] = Helper.objects.order_by("-created_at")[:6]
        context["recent_assignments"] = DriverHelperAssignment.objects.select_related(
            "trip", "trip__route", "driver", "helper"
        ).order_by("-created_at")[:6]
        return context


class AssignmentManagementView(DashboardBaseView, TemplateView):
    template_name = "dashboard/assignments.html"
    section_key = "assignments"

    def get_form(self, data=None):
        initial = {}
        trip_id = self.request.GET.get("trip")
        if trip_id and not data:
            initial["trip"] = trip_id
            assignment = DriverHelperAssignment.objects.filter(trip_id=trip_id).select_related("driver", "helper").first()
            if assignment:
                initial.update(
                    {
                        "driver": assignment.driver_id,
                        "helper": assignment.helper_id,
                        "remarks": assignment.remarks,
                    }
                )
        return DriverHelperAssignmentForm(data=data, initial=initial)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = kwargs.get("form") or self.get_form()
        context["assignment_count"] = DriverHelperAssignment.objects.count()
        context["unassigned_trip_count"] = Trip.objects.filter(
            status__in=["open", "scheduled", "full"], staff_assignment__isnull=True
        ).count()
        context["recent_assignments"] = DriverHelperAssignment.objects.select_related(
            "trip", "trip__route", "trip__bus", "driver", "helper"
        ).order_by("-created_at")[:10]
        context["upcoming_trips"] = Trip.objects.select_related("route", "bus").order_by("travel_date", "departure_datetime")[:10]
        return context

    def post(self, request, *args, **kwargs):
        form = self.get_form(data=request.POST)
        if form.is_valid():
            trip = form.cleaned_data["trip"]
            assignment, created = DriverHelperAssignment.objects.update_or_create(
                trip=trip,
                defaults={
                    "driver": form.cleaned_data["driver"],
                    "helper": form.cleaned_data["helper"],
                    "remarks": form.cleaned_data["remarks"],
                    "route": trip.route,
                    "bus": trip.bus,
                },
            )
            messages.success(
                request,
                "Assignment created successfully." if created else "Assignment updated successfully.",
            )
            return redirect("dashboard:assignments")
        return self.render_to_response(self.get_context_data(form=form))


class ReportsView(DashboardBaseView, TemplateView):
    template_name = "dashboard/reports.html"
    section_key = "reports"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        confirmed_bookings = Booking.objects.filter(status=BookingStatus.CONFIRMED)
        successful_payments = Payment.objects.filter(status=PaymentStatus.SUCCESS)

        context["report_cards"] = [
            {
                "label": "Confirmed Bookings",
                "value": confirmed_bookings.count(),
            },
            {
                "label": "Total Revenue",
                "value": f"NPR {confirmed_bookings.aggregate(total=Coalesce(Sum('total_amount'), Value(0)))['total']}",
            },
            {
                "label": "Successful Payments",
                "value": successful_payments.count(),
            },
            {
                "label": "Failed Payments",
                "value": Payment.objects.filter(status__in=[PaymentStatus.FAILED, PaymentStatus.CANCELLED]).count(),
            },
        ]

        context["popular_routes"] = (
            confirmed_bookings.values(
                "trip__route__source_city",
                "trip__route__destination_city",
            )
            .annotate(
                bookings=Count("id"),
                revenue=Coalesce(Sum("total_amount"), Value(0)),
            )
            .order_by("-bookings", "-revenue")[:8]
        )

        context["payment_breakdown"] = (
            Payment.objects.values("status")
            .annotate(total=Count("id"), amount=Coalesce(Sum("amount"), Value(0)))
            .order_by("status")
        )

        occupancy_rows = []
        for trip in Trip.objects.select_related("route", "bus").order_by("-travel_date", "departure_datetime")[:10]:
            booked = BookingSeat.objects.filter(
                trip=trip,
                booking__status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
            ).count()
            capacity = trip.bus.total_seats or 0
            occupancy = round((booked / capacity) * 100, 1) if capacity else 0
            occupancy_rows.append(
                {
                    "route": str(trip.route),
                    "travel_date": trip.travel_date,
                    "bus": trip.bus.bus_name,
                    "booked": booked,
                    "capacity": capacity,
                    "occupancy": occupancy,
                }
            )
        context["occupancy_rows"] = occupancy_rows

        context["daily_booking_rows"] = (
            Booking.objects.values("created_at__date")
            .annotate(
                bookings=Count("id"),
                revenue=Coalesce(Sum("total_amount"), Value(0)),
            )
            .order_by("-created_at__date")[:10]
        )

        return context


class DriverDashboardHomeView(DriverDashboardBaseView, TemplateView):
    template_name = "dashboard/driver_home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        driver = self.get_driver()
        assignments = DriverHelperAssignment.objects.select_related(
            "trip", "trip__route", "trip__bus"
        ).filter(driver=driver).order_by("trip__travel_date", "trip__departure_datetime")
        upcoming_assignments = assignments.filter(
            trip__travel_date__gte=timezone.localdate(),
            trip__status__in=["scheduled", "open", "full", "departed"],
        )
        booking_stats = Booking.objects.filter(
            trip__staff_assignment__driver=driver,
            status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
        )
        context["stats"] = [
            {"label": "Assigned Trips", "value": assignments.count()},
            {"label": "Upcoming Trips", "value": upcoming_assignments.count()},
            {"label": "Booked Seats", "value": BookingSeat.objects.filter(trip__staff_assignment__driver=driver).count()},
            {"label": "Paid Bookings", "value": booking_stats.filter(payment__status=PaymentStatus.SUCCESS).count()},
        ]
        context["next_trip"] = upcoming_assignments.first()
        context["trip_rows"] = []
        for assignment in upcoming_assignments[:8]:
            trip = assignment.trip
            paid_count = trip.bookings.filter(payment__status=PaymentStatus.SUCCESS).count()
            unpaid_count = trip.bookings.filter(status=BookingStatus.PENDING).exclude(payment__status=PaymentStatus.SUCCESS).count()
            booked_seats = BookingSeat.objects.filter(trip=trip).count()
            context["trip_rows"].append(
                {
                    "trip": trip,
                    "booked_seats": booked_seats,
                    "paid_count": paid_count,
                    "unpaid_count": unpaid_count,
                }
            )
        return context


class DriverTripDetailView(DriverDashboardBaseView, DetailView):
    template_name = "dashboard/driver_trip_detail.html"
    model = Trip
    context_object_name = "trip"
    section_key = "driver_trips"

    def get_queryset(self):
        return Trip.objects.select_related("route", "bus", "staff_assignment").filter(
            staff_assignment__driver=self.get_driver()
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bookings = (
            Booking.objects.select_related("payment", "user")
            .prefetch_related("seats__passenger")
            .filter(trip=self.object)
            .order_by("created_at")
        )
        context["bookings"] = bookings
        context["booked_seat_count"] = BookingSeat.objects.filter(trip=self.object).count()
        context["paid_booking_count"] = bookings.filter(payment__status=PaymentStatus.SUCCESS).count()
        context["unpaid_booking_count"] = bookings.exclude(payment__status=PaymentStatus.SUCCESS).filter(
            status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED]
        ).count()
        context["booking_rows"] = []
        for booking in bookings:
            seat_numbers = ", ".join(booking.seats.order_by("seat_number").values_list("seat_number", flat=True))
            payment = getattr(booking, "payment", None)
            context["booking_rows"].append(
                {
                    "booking_code": booking.booking_code,
                    "contact_name": booking.contact_name,
                    "contact_email": booking.contact_email or booking.user.email,
                    "seats": seat_numbers,
                    "booking_status": booking.get_status_display(),
                    "payment_status": payment.get_status_display() if payment else "Pending",
                }
            )
        return context


class DriverStartTripView(DriverRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        driver = request.user.driver_profile
        trip = Trip.objects.filter(pk=kwargs["pk"], staff_assignment__driver=driver).first()
        if not trip:
            messages.error(request, "The selected trip is not assigned to this driver account.")
            return redirect("dashboard:driver_home")
        notified_count = start_trip_and_notify_passengers(trip, driver)
        if notified_count:
            messages.success(request, f"Trip started and {notified_count} reminder emails were sent to passengers.")
        else:
            messages.warning(request, "Trip status was updated, but no reminder emails were sent.")
        return redirect("dashboard:driver_trip_detail", pk=trip.pk)
