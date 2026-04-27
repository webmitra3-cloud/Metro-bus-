from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("search/", views.SearchResultsView.as_view(), name="search_results"),
    path("trip/<int:pk>/", views.BusDetailView.as_view(), name="bus_detail"),
    path("trip/<int:pk>/seats/", views.SeatSelectionView.as_view(), name="seat_selection"),
    path("trip/<int:pk>/passengers/", views.PassengerDetailsView.as_view(), name="passenger_details"),
    path("trip/<int:pk>/summary/", views.BookingSummaryView.as_view(), name="booking_summary"),
    path("success/<slug:booking_code>/", views.BookingSuccessView.as_view(), name="booking_success"),
]
