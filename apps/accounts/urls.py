from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("bookings/", views.BookingHistoryView.as_view(), name="booking_history"),
    path("bookings/<slug:booking_code>/", views.BookingDetailView.as_view(), name="booking_detail"),
    path("password-reset/", views.AccountPasswordResetView.as_view(), name="password_reset"),
    path("password-reset/done/", views.AccountPasswordResetDoneView.as_view(), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", views.AccountPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("reset/complete/", views.AccountPasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("password-change/", views.AccountPasswordChangeView.as_view(), name="password_change"),
    path("security/", views.AccountSecurityView.as_view(), name="security"),
]
