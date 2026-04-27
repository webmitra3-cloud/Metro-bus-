from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from .models import UserRole


class StaffRequiredMixin(UserPassesTestMixin):
    raise_exception = True

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in {UserRole.STAFF, UserRole.ADMIN}

    def handle_no_permission(self):
        raise PermissionDenied("You do not have permission to access this area.")


class AdminRequiredMixin(UserPassesTestMixin):
    raise_exception = True

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and (user.role == UserRole.ADMIN or user.is_superuser)

    def handle_no_permission(self):
        raise PermissionDenied("Administrator access is required.")


class DriverRequiredMixin(UserPassesTestMixin):
    raise_exception = True

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role == UserRole.DRIVER

    def handle_no_permission(self):
        raise PermissionDenied("Driver access is required.")
