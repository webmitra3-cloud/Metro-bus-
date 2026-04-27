from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("apps.core.urls", namespace="core")),
    path("accounts/", include("apps.accounts.urls", namespace="accounts")),
    path("fleet/", include("apps.fleet.urls", namespace="fleet")),
    path("operations/", include("apps.operations.urls", namespace="operations")),
    path("bookings/", include("apps.bookings.urls", namespace="bookings")),
    path("payments/", include("apps.payments.urls", namespace="payments")),
    path("tickets/", include("apps.tickets.urls", namespace="tickets")),
    path("dashboard/", include("apps.dashboard.urls", namespace="dashboard")),
    path("notifications/", include("apps.notifications.urls", namespace="notifications")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
