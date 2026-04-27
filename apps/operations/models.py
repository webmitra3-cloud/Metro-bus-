from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TimestampedModel


class RouteStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class Route(TimestampedModel):
    source_city = models.CharField(max_length=120)
    destination_city = models.CharField(max_length=120)
    distance_km = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    estimated_duration = models.DurationField(blank=True, null=True)
    route_code = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=RouteStatus.choices, default=RouteStatus.ACTIVE)

    class Meta:
        ordering = ["source_city", "destination_city"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_city", "destination_city", "route_code"],
                name="unique_route_direction_code",
            )
        ]

    def __str__(self) -> str:
        return f"{self.source_city} to {self.destination_city}"


class BoardingPoint(TimestampedModel):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="boarding_points")
    name = models.CharField(max_length=150)
    location = models.CharField(max_length=255, blank=True)
    reporting_time = models.TimeField(blank=True, null=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["route", "order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["route", "name"], name="unique_boarding_point_per_route")
        ]

    def __str__(self) -> str:
        return f"{self.route}: {self.name}"


class DroppingPoint(TimestampedModel):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="dropping_points")
    name = models.CharField(max_length=150)
    location = models.CharField(max_length=255, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["route", "order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["route", "name"], name="unique_dropping_point_per_route")
        ]

    def __str__(self) -> str:
        return f"{self.route}: {self.name}"


class ScheduleStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class Schedule(TimestampedModel):
    route = models.ForeignKey("operations.Route", on_delete=models.PROTECT, related_name="schedules")
    bus = models.ForeignKey("fleet.Bus", on_delete=models.PROTECT, related_name="schedules")
    departure_time = models.TimeField()
    arrival_time = models.TimeField()
    base_fare = models.DecimalField(max_digits=10, decimal_places=2)
    boarding_point = models.ForeignKey(
        BoardingPoint,
        on_delete=models.SET_NULL,
        related_name="schedule_boardings",
        blank=True,
        null=True,
    )
    dropping_point = models.ForeignKey(
        DroppingPoint,
        on_delete=models.SET_NULL,
        related_name="schedule_droppings",
        blank=True,
        null=True,
    )
    status = models.CharField(max_length=20, choices=ScheduleStatus.choices, default=ScheduleStatus.ACTIVE)

    class Meta:
        ordering = ["route", "departure_time"]

    def __str__(self) -> str:
        return f"{self.route} - {self.departure_time}"


class TripStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    OPEN = "open", "Open"
    FULL = "full", "Full"
    DEPARTED = "departed", "Departed"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class Trip(TimestampedModel):
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name="trips")
    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name="trips")
    bus = models.ForeignKey("fleet.Bus", on_delete=models.PROTECT, related_name="trips")
    travel_date = models.DateField()
    departure_datetime = models.DateTimeField()
    arrival_datetime = models.DateTimeField()
    fare = models.DecimalField(max_digits=10, decimal_places=2)
    available_seats_cache = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(blank=True, null=True)
    started_by_driver = models.ForeignKey(
        "fleet.Driver",
        on_delete=models.SET_NULL,
        related_name="started_trips",
        blank=True,
        null=True,
    )
    status = models.CharField(max_length=20, choices=TripStatus.choices, default=TripStatus.OPEN)

    class Meta:
        ordering = ["-travel_date", "departure_datetime"]
        constraints = [
            models.UniqueConstraint(fields=["schedule", "travel_date"], name="unique_trip_per_schedule_date")
        ]

    def clean(self):
        if self.schedule_id:
            if self.route_id and self.route_id != self.schedule.route_id:
                raise ValidationError("Trip route must match the selected schedule route.")
            if self.bus_id and self.bus_id != self.schedule.bus_id:
                raise ValidationError("Trip bus must match the selected schedule bus.")

    def save(self, *args, **kwargs):
        if self.schedule_id:
            self.route_id = self.schedule.route_id
            self.bus_id = self.schedule.bus_id
            if not self.fare:
                self.fare = self.schedule.base_fare
        if not self.available_seats_cache and self.bus_id:
            self.available_seats_cache = self.bus.total_seats
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.route} on {self.travel_date}"


class DriverHelperAssignment(TimestampedModel):
    trip = models.OneToOneField(Trip, on_delete=models.CASCADE, related_name="staff_assignment")
    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name="staff_assignments")
    bus = models.ForeignKey("fleet.Bus", on_delete=models.PROTECT, related_name="staff_assignments")
    driver = models.ForeignKey("fleet.Driver", on_delete=models.PROTECT, related_name="trip_assignments")
    helper = models.ForeignKey("fleet.Helper", on_delete=models.PROTECT, related_name="trip_assignments")
    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        if self.trip_id:
            if self.route_id and self.route_id != self.trip.route_id:
                raise ValidationError("Assignment route must match the trip route.")
            if self.bus_id and self.bus_id != self.trip.bus_id:
                raise ValidationError("Assignment bus must match the trip bus.")

    def save(self, *args, **kwargs):
        if self.trip_id:
            self.route_id = self.trip.route_id
            self.bus_id = self.trip.bus_id
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.trip} - {self.driver} / {self.helper}"
