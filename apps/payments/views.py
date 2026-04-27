from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, TemplateView

from apps.bookings.models import Booking, BookingStatus

from .models import Payment
from .services import KhaltiAPIError, initiate_khalti_payment, verify_khalti_payment


class PaymentDetailView(LoginRequiredMixin, DetailView):
    template_name = "frontend/payments/detail.html"
    model = Payment
    context_object_name = "payment"
    slug_field = "booking__booking_code"
    slug_url_kwarg = "booking_code"

    def get_queryset(self):
        queryset = Payment.objects.select_related("booking", "booking__trip", "booking__trip__route")
        if self.request.user.is_superuser or getattr(self.request.user, "role", "") in {"admin", "staff"}:
            return queryset
        return queryset.filter(booking__user=self.request.user)


class KhaltiInitiateView(LoginRequiredMixin, View):
    def post(self, request, booking_code, *args, **kwargs):
        booking = get_object_or_404(Booking.objects.select_related("payment"), booking_code=booking_code, user=request.user)
        if booking.status == BookingStatus.CONFIRMED:
            messages.info(request, "This booking is already confirmed.")
            return redirect("bookings:booking_success", booking_code=booking.booking_code)
        try:
            _, response = initiate_khalti_payment(booking, request)
        except KhaltiAPIError as exc:
            messages.error(request, str(exc))
            return redirect("bookings:booking_success", booking_code=booking.booking_code)

        payment_url = response.get("payment_url")
        if not payment_url:
            messages.error(request, "Khalti did not return a payment URL.")
            return redirect("bookings:booking_success", booking_code=booking.booking_code)
        return redirect(payment_url)


class KhaltiCallbackView(TemplateView):
    template_name = "frontend/payments/callback_result.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pidx = self.request.GET.get("pidx", "")
        callback_status = self.request.GET.get("status", "")
        purchase_order_id = self.request.GET.get("purchase_order_id", "")
        if not pidx:
            context["verification_error"] = "Khalti did not return a valid payment identifier."
            return context

        payment = get_object_or_404(
            Payment.objects.select_related("booking", "booking__trip", "booking__trip__route"),
            pidx=pidx,
        )
        if purchase_order_id and purchase_order_id != payment.booking.booking_code:
            context["payment"] = payment
            context["verification_error"] = "Khalti purchase order reference did not match this booking."
            messages.error(self.request, context["verification_error"])
            return context

        try:
            payment, verification_response = verify_khalti_payment(payment)
            context["verification_response"] = verification_response
            context["callback_status"] = callback_status
        except KhaltiAPIError as exc:
            context["verification_error"] = str(exc)
            messages.error(self.request, str(exc))
        context["payment"] = payment
        return context


class PaymentFailureView(LoginRequiredMixin, TemplateView):
    template_name = "frontend/payments/failure.html"
