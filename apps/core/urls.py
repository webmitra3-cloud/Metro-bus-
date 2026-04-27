from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("about/", views.AboutView.as_view(), name="about"),
    path("contact/", views.ContactView.as_view(), name="contact"),
    path("faq/", views.FAQView.as_view(), name="faq"),
    path("offers/", views.OffersView.as_view(), name="offers"),
    path("testimonials/", views.TestimonialsView.as_view(), name="testimonials"),
]
