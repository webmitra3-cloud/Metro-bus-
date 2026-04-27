from apps.bookings.models import Booking
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView as DjangoLoginView,
    LogoutView as DjangoLogoutView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from .forms import (
    LoginForm,
    MetroPasswordChangeForm,
    MetroPasswordResetForm,
    MetroSetPasswordForm,
    RegistrationForm,
    UserProfileForm,
    UserUpdateForm,
)
from .models import UserProfile, UserRole


class LoginView(DjangoLoginView):
    template_name = "frontend/accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(self.request, "You are now signed in.")
        return super().form_valid(form)

    def get_success_url(self):
        user = self.request.user
        if user.role in {UserRole.ADMIN, UserRole.STAFF} or user.is_superuser:
            return reverse("dashboard:home")
        if user.role == UserRole.DRIVER:
            return reverse("dashboard:driver_home")
        next_url = self.get_redirect_url()
        return next_url or reverse("accounts:profile")


class LogoutView(DjangoLogoutView):
    next_page = reverse_lazy("core:home")


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "frontend/accounts/register.html"
    success_url = reverse_lazy("accounts:profile")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("accounts:profile")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Welcome to Metro Bus. Your account is ready.")
        return response


class ProfileView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    form_class = UserProfileForm
    template_name = "frontend/accounts/profile.html"
    success_url = reverse_lazy("accounts:profile")
    success_message = "Your profile has been updated."

    def get_object(self, queryset=None):
        profile, _ = UserProfile.objects.get_or_create(user=self.request.user)
        return profile

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("user_form", UserUpdateForm(instance=self.request.user))
        context["booking_count"] = self.request.user.bookings.count()
        context["recent_bookings"] = self.request.user.bookings.select_related("trip", "trip__route").order_by("-created_at")[:5]
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = self.get_form()
        user_form = UserUpdateForm(request.POST, instance=request.user)
        if form.is_valid() and user_form.is_valid():
            user_form.save()
            return self.form_valid(form)
        return self.form_invalid(form, user_form)

    def form_invalid(self, form, user_form=None):
        context = self.get_context_data(form=form, user_form=user_form or UserUpdateForm(instance=self.request.user))
        return self.render_to_response(context)


class AccountPasswordResetView(SuccessMessageMixin, PasswordResetView):
    template_name = "frontend/accounts/password_reset.html"
    email_template_name = "frontend/accounts/emails/password_reset_email.txt"
    subject_template_name = "frontend/accounts/emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")
    form_class = MetroPasswordResetForm
    success_message = "Password reset instructions have been sent if the email exists in our system."


class AccountPasswordResetDoneView(PasswordResetDoneView):
    template_name = "frontend/accounts/password_reset_done.html"


class AccountPasswordResetConfirmView(SuccessMessageMixin, PasswordResetConfirmView):
    template_name = "frontend/accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")
    form_class = MetroSetPasswordForm
    success_message = "Your password has been reset successfully."


class AccountPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "frontend/accounts/password_reset_complete.html"


class AccountPasswordChangeView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    template_name = "frontend/accounts/password_change.html"
    form_class = MetroPasswordChangeForm
    success_url = reverse_lazy("accounts:profile")
    success_message = "Your password has been changed successfully."


class AccountSecurityView(LoginRequiredMixin, TemplateView):
    template_name = "frontend/accounts/security.html"


class BookingHistoryView(LoginRequiredMixin, ListView):
    template_name = "frontend/accounts/booking_history.html"
    context_object_name = "bookings"
    paginate_by = 10

    def get_queryset(self):
        return (
            Booking.objects.select_related("trip", "trip__route", "payment", "ticket")
            .filter(user=self.request.user)
            .order_by("-created_at")
        )


class BookingDetailView(LoginRequiredMixin, DetailView):
    template_name = "frontend/accounts/booking_detail.html"
    context_object_name = "booking"
    slug_field = "booking_code"
    slug_url_kwarg = "booking_code"

    def get_queryset(self):
        return (
            Booking.objects.select_related("trip", "trip__route", "trip__bus", "payment", "ticket", "invoice")
            .prefetch_related("seats__passenger")
            .filter(user=self.request.user)
        )
