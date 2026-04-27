from django.contrib import admin

from .models import BoardingPoint, DriverHelperAssignment, DroppingPoint, Route, Schedule, Trip


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("route_code", "source_city", "destination_city", "distance_km", "status")
    list_filter = ("status",)
    search_fields = ("route_code", "source_city", "destination_city")


@admin.register(BoardingPoint)
class BoardingPointAdmin(admin.ModelAdmin):
    list_display = ("name", "route", "reporting_time", "order", "is_active")
    list_filter = ("is_active", "route")
    search_fields = ("name", "route__source_city", "route__destination_city")


@admin.register(DroppingPoint)
class DroppingPointAdmin(admin.ModelAdmin):
    list_display = ("name", "route", "order", "is_active")
    list_filter = ("is_active", "route")
    search_fields = ("name", "route__source_city", "route__destination_city")


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    list_display = ("route", "bus", "departure_time", "arrival_time", "base_fare", "status")
    list_filter = ("status", "route", "bus__bus_type")
    search_fields = ("route__source_city", "route__destination_city", "bus__bus_name", "bus__bus_number")


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ("route", "bus", "travel_date", "fare", "available_seats_cache", "status", "started_at")
    list_filter = ("status", "travel_date", "route")
    search_fields = ("route__source_city", "route__destination_city", "bus__bus_name", "bus__bus_number")
    date_hierarchy = "travel_date"


@admin.register(DriverHelperAssignment)
class DriverHelperAssignmentAdmin(admin.ModelAdmin):
    list_display = ("trip", "driver", "helper", "bus", "route", "created_at")
    list_filter = ("route", "bus")
    search_fields = ("trip__route__source_city", "trip__route__destination_city", "driver__full_name", "helper__full_name")
