from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.DashboardHomeView.as_view(), name="home"),
    path("buses/", views.BusManagementView.as_view(), name="buses"),
    path("routes/", views.RouteManagementView.as_view(), name="routes"),
    path("trips/", views.TripManagementView.as_view(), name="trips"),
    path("bookings/", views.BookingManagementView.as_view(), name="bookings"),
    path("payments/", views.PaymentManagementView.as_view(), name="payments"),
    path("staff/", views.StaffManagementView.as_view(), name="staff"),
    path("assignments/", views.AssignmentManagementView.as_view(), name="assignments"),
    path("messages/", views.ContactMessageManagementView.as_view(), name="messages"),
    path("reports/", views.ReportsView.as_view(), name="reports"),
    path("driver/", views.DriverDashboardHomeView.as_view(), name="driver_home"),
    path("driver/trips/<int:pk>/", views.DriverTripDetailView.as_view(), name="driver_trip_detail"),
    path("driver/trips/<int:pk>/start/", views.DriverStartTripView.as_view(), name="driver_start_trip"),
]
