from django.db import models

from apps.accounts.models import User
from apps.core.models import NamedTimestampedModel, TimestampedModel


class BusType(NamedTimestampedModel):
    description = models.TextField(blank=True)


class Amenity(NamedTimestampedModel):
    icon = models.CharField(max_length=100, blank=True)
    description = models.CharField(max_length=255, blank=True)


class SeatLayoutTemplate(TimestampedModel):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=50, unique=True)
    rows = models.PositiveIntegerField()
    columns = models.PositiveIntegerField()
    left_section_columns = models.PositiveIntegerField(default=2)
    right_section_columns = models.PositiveIntegerField(default=2)
    has_upper_deck = models.BooleanField(default=False)
    total_seats = models.PositiveIntegerField()
    layout_json = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class BusStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"
    MAINTENANCE = "maintenance", "Maintenance"


class Bus(TimestampedModel):
    bus_number = models.CharField(max_length=50, unique=True)
    bus_name = models.CharField(max_length=150)
    bus_type = models.ForeignKey(BusType, on_delete=models.PROTECT, related_name="buses")
    total_seats = models.PositiveIntegerField()
    seat_layout_template = models.ForeignKey(
        SeatLayoutTemplate,
        on_delete=models.PROTECT,
        related_name="buses",
        blank=True,
        null=True,
    )
    registration_number = models.CharField(max_length=50, blank=True)
    image = models.ImageField(upload_to="buses/", blank=True, null=True)
    color = models.CharField(max_length=50, blank=True)
    amenities = models.ManyToManyField(Amenity, related_name="buses", blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=BusStatus.choices, default=BusStatus.ACTIVE)

    class Meta:
        ordering = ["bus_name", "bus_number"]

    def __str__(self) -> str:
        return f"{self.bus_name} ({self.bus_number})"


class StaffStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"
    ON_LEAVE = "on_leave", "On Leave"


class Driver(TimestampedModel):
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        related_name="driver_profile",
        blank=True,
        null=True,
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    license_number = models.CharField(max_length=100, unique=True)
    address = models.CharField(max_length=255)
    citizenship_number = models.CharField(max_length=100, blank=True)
    years_of_experience = models.PositiveIntegerField(default=0)
    photo = models.ImageField(upload_to="drivers/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=StaffStatus.choices, default=StaffStatus.ACTIVE)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name


class Helper(TimestampedModel):
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    address = models.CharField(max_length=255)
    citizenship_number = models.CharField(max_length=100, blank=True)
    photo = models.ImageField(upload_to="helpers/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=StaffStatus.choices, default=StaffStatus.ACTIVE)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name
