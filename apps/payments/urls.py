from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("<slug:booking_code>/", views.PaymentDetailView.as_view(), name="detail"),
    path("<slug:booking_code>/khalti/initiate/", views.KhaltiInitiateView.as_view(), name="khalti_initiate"),
    path("khalti/callback/", views.KhaltiCallbackView.as_view(), name="khalti_callback"),
    path("failure/", views.PaymentFailureView.as_view(), name="failure"),
]
