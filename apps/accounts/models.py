from django.contrib.auth.models import AbstractUser
from django.db import models

from apps.core.models import TimestampedModel


class UserRole(models.TextChoices):
    PASSENGER = "passenger", "Passenger"
    STAFF = "staff", "Staff"
    ADMIN = "admin", "Admin"
    DRIVER = "driver", "Driver"


class User(AbstractUser, TimestampedModel):
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=UserRole.choices, default=UserRole.PASSENGER)
    is_verified = models.BooleanField(default=False)
    address = models.CharField(max_length=255, blank=True)

    def __str__(self) -> str:
        return self.get_full_name() or self.username


class GenderChoice(models.TextChoices):
    MALE = "male", "Male"
    FEMALE = "female", "Female"
    OTHER = "other", "Other"


class UserProfile(TimestampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=255, blank=True)
    address = models.CharField(max_length=255, blank=True)
    profile_image = models.ImageField(upload_to="profiles/", blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=10, choices=GenderChoice.choices, blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True)

    def __str__(self) -> str:
        return f"{self.user.username} profile"
