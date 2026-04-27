from django.urls import path

from . import views

app_name = "tickets"

urlpatterns = [
    path("ticket/<slug:ticket_number>/", views.TicketDetailView.as_view(), name="ticket_detail"),
    path("invoice/<slug:invoice_number>/", views.InvoiceDetailView.as_view(), name="invoice_detail"),
]
