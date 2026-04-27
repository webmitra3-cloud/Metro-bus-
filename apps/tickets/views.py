from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView

from .models import Invoice, Ticket


class TicketDetailView(LoginRequiredMixin, DetailView):
    template_name = "frontend/tickets/ticket_detail.html"
    model = Ticket
    context_object_name = "ticket"
    slug_field = "ticket_number"
    slug_url_kwarg = "ticket_number"

    def get_queryset(self):
        queryset = Ticket.objects.select_related(
            "booking",
            "booking__trip",
            "booking__trip__route",
            "booking__trip__bus",
            "booking__trip__bus__bus_type",
        ).prefetch_related("booking__seats__passenger")
        if self.request.user.is_superuser or getattr(self.request.user, "role", "") in {"admin", "staff"}:
            return queryset
        return queryset.filter(booking__user=self.request.user)


class InvoiceDetailView(LoginRequiredMixin, DetailView):
    template_name = "frontend/tickets/invoice_detail.html"
    model = Invoice
    context_object_name = "invoice"
    slug_field = "invoice_number"
    slug_url_kwarg = "invoice_number"

    def get_queryset(self):
        queryset = Invoice.objects.select_related(
            "booking",
            "booking__trip",
            "booking__trip__route",
            "booking__trip__bus",
        ).prefetch_related("booking__seats__passenger")
        if self.request.user.is_superuser or getattr(self.request.user, "role", "") in {"admin", "staff"}:
            return queryset
        return queryset.filter(booking__user=self.request.user)
