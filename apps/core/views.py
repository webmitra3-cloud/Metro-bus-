from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, Min
from django.utils import timezone
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from .models import ContactMessage, FAQ, Offer, Testimonial
from apps.fleet.models import BusType
from apps.operations.models import Route, Trip


class HomeView(TemplateView):
    template_name = "frontend/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        cities = sorted(
            {
                city
                for route in Route.objects.filter(status="active").values_list("source_city", "destination_city")
                for city in route
                if city
            }
        )
        context["cities"] = cities
        context["bus_types"] = BusType.objects.filter(is_active=True).order_by("name")
        popular_routes = []
        route_rows = (
            Trip.objects.select_related("route")
            .filter(status__in=["open", "scheduled"], travel_date__gte=timezone.localdate())
            .values(
                "route__source_city",
                "route__destination_city",
                "route__estimated_duration",
            )
            .annotate(trip_count=Count("id"), min_fare=Min("fare"))
            .order_by("-trip_count", "min_fare")[:3]
        )
        for row in route_rows:
            duration = row["route__estimated_duration"]
            duration_label = ""
            if duration:
                total_seconds = int(duration.total_seconds())
                hours, remainder = divmod(total_seconds, 3600)
                minutes = remainder // 60
                duration_label = f"{hours}h {minutes}m"
            popular_routes.append(
                {
                    "route": f"{row['route__source_city']} to {row['route__destination_city']}",
                    "duration": duration_label or "Premium route",
                    "fare": f"NPR {row['min_fare']}",
                    "source": row["route__source_city"],
                    "destination": row["route__destination_city"],
                }
            )
        context["popular_routes"] = popular_routes
        context["offers"] = (
            Offer.objects.filter(is_active=True, valid_until__gte=timezone.localdate())
            .order_by("-discount_percentage", "valid_until")[:3]
        )
        context["testimonials"] = Testimonial.objects.filter(is_active=True).order_by("-is_featured", "-created_at")[:3]
        context["featured_faqs"] = FAQ.objects.filter(is_active=True).order_by("order")[:4]
        return context


class AboutView(TemplateView):
    template_name = "frontend/about.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["principles"] = [
            "Premium passenger experience from search to ticketing",
            "Operational visibility for routes, schedules, and staff assignments",
            "Trust-focused design with clear fares, seat status, and payment feedback",
        ]
        context["metrics"] = [
            {"value": "50+", "label": "Premium buses"},
            {"value": "30+", "label": "Intercity routes"},
            {"value": "100+", "label": "Daily departures"},
        ]
        return context


class ContactView(CreateView):
    template_name = "frontend/contact.html"
    model = ContactMessage
    fields = ["name", "email", "phone", "subject", "message"]
    success_url = reverse_lazy("core:contact")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["contact_cards"] = [
            {"title": "Booking Support", "detail": "+977-9800000000", "meta": "Daily, 6 AM to 10 PM"},
            {"title": "Email Desk", "detail": "support@metrobus.com", "meta": "Replies within one business day"},
            {"title": "Head Office", "detail": "New Baneshwor, Kathmandu", "meta": "Transport operations and administration"},
        ]
        return context

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        for field in form.fields.values():
            field.widget.attrs["class"] = "form-control"
        form.fields["name"].widget.attrs["placeholder"] = "Your full name"
        form.fields["email"].widget.attrs["placeholder"] = "you@example.com"
        form.fields["phone"].widget.attrs["placeholder"] = "+977-98XXXXXXXX"
        form.fields["subject"].widget.attrs["placeholder"] = "How can we help?"
        form.fields["message"].widget.attrs.update({"rows": 6, "placeholder": "Write your message"})
        return form

    def form_valid(self, form):
        messages.success(self.request, "Your message has been sent successfully.")
        return super().form_valid(form)


class FAQView(TemplateView):
    template_name = "frontend/faq.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["faqs"] = FAQ.objects.filter(is_active=True).order_by("order", "question")
        return context


class OffersView(TemplateView):
    template_name = "frontend/offers.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["offers"] = Offer.objects.filter(is_active=True).order_by("-valid_until", "title")
        context["upcoming_trip_count"] = Trip.objects.filter(
            status__in=["open", "scheduled"], travel_date__gte=timezone.localdate()
        ).count()
        return context


class TestimonialsView(TemplateView):
    template_name = "frontend/testimonials.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        testimonials = Testimonial.objects.filter(is_active=True).order_by("-is_featured", "-created_at")
        context["testimonials"] = testimonials
        context["average_rating"] = (
            round(sum(item.rating for item in testimonials) / testimonials.count(), 1) if testimonials.exists() else 0
        )
        return context
