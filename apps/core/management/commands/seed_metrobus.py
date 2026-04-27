from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.bookings.models import Booking, BookingSeat, BookingStatus, Passenger
from apps.bookings.services import refresh_trip_available_seats
from apps.core.models import Banner, ContactMessage, FAQ, Offer, Testimonial
from apps.fleet.models import Amenity, Bus, BusStatus, BusType, Driver, Helper, SeatLayoutTemplate, StaffStatus
from apps.notifications.models import Notification, NotificationType
from apps.operations.models import (
    BoardingPoint,
    DriverHelperAssignment,
    DroppingPoint,
    Route,
    RouteStatus,
    Schedule,
    ScheduleStatus,
    Trip,
    TripStatus,
)
from apps.payments.models import Payment, PaymentProvider, PaymentStatus
from apps.tickets.services import issue_documents_for_booking

User = get_user_model()

DEMO_PASSWORD = "MetroBus123!"


class Command(BaseCommand):
    help = "Seed realistic demo data for the Metro Bus project."

    def handle(self, *args, **options):
        with transaction.atomic():
            self.stdout.write(self.style.NOTICE("Seeding Metro Bus demo data..."))
            users = self.seed_users()
            bus_types = self.seed_bus_types()
            amenities = self.seed_amenities()
            layouts = self.seed_layouts()
            buses = self.seed_buses(bus_types, amenities, layouts)
            routes = self.seed_routes()
            route_points = self.seed_route_points(routes)
            schedules = self.seed_schedules(routes, buses, route_points)
            trips = self.seed_trips(schedules)
            drivers = self.seed_drivers()
            helpers = self.seed_helpers()
            self.seed_assignments(trips, drivers, helpers)
            self.seed_content()
            self.seed_messages()
            self.seed_demo_transactions(users, trips)
            self.seed_notifications(users)
        self.stdout.write(self.style.SUCCESS("Metro Bus demo data seeded successfully."))
        self.stdout.write(self.style.SUCCESS(f"Admin login: admin@metrobus.com / {DEMO_PASSWORD}"))
        self.stdout.write(self.style.SUCCESS(f"Staff login: staff@metrobus.com / {DEMO_PASSWORD}"))
        self.stdout.write(self.style.SUCCESS(f"Passenger login: user@metrobus.com / {DEMO_PASSWORD}"))

    def create_or_update_user(self, username, email, role, first_name, last_name, is_staff=False, is_superuser=False, phone=""):
        user, created = User.objects.update_or_create(
            email=email,
            defaults={
                "username": username,
                "first_name": first_name,
                "last_name": last_name,
                "role": role,
                "is_staff": is_staff or is_superuser,
                "is_superuser": is_superuser,
                "is_active": True,
                "is_verified": True,
                "phone": phone,
            },
        )
        user.set_password(DEMO_PASSWORD)
        user.save()
        profile = getattr(user, "profile", None)
        if profile:
            profile.full_name = f"{first_name} {last_name}".strip()
            profile.address = "Kathmandu, Nepal"
            profile.save(update_fields=["full_name", "address", "updated_at"])
        self.stdout.write(f"  {'Created' if created else 'Updated'} user {email}")
        return user

    def seed_users(self):
        users = {
            "admin": self.create_or_update_user(
                "admin",
                "admin@metrobus.com",
                UserRole.ADMIN,
                "Metro",
                "Admin",
                is_staff=True,
                is_superuser=True,
                phone="+9779800000001",
            ),
            "staff": self.create_or_update_user(
                "staff",
                "staff@metrobus.com",
                UserRole.STAFF,
                "Operations",
                "Lead",
                is_staff=True,
                phone="+9779800000002",
            ),
            "user": self.create_or_update_user(
                "user",
                "user@metrobus.com",
                UserRole.PASSENGER,
                "Demo",
                "Passenger",
                phone="+9779800000099",
            ),
        }

        staff_names = [
            ("dispatch", "dispatch@metrobus.com", "Sanjay", "Shrestha"),
            ("support", "support@metrobus.com", "Mina", "Gurung"),
        ]
        for index, item in enumerate(staff_names, start=3):
            self.create_or_update_user(
                item[0],
                item[1],
                UserRole.STAFF,
                item[2],
                item[3],
                is_staff=True,
                phone=f"+977980000000{index}",
            )

        passenger_names = [
            ("anisha", "anisha@metrobus.com", "Anisha", "Karki"),
            ("rohan", "rohan@metrobus.com", "Rohan", "Basnet"),
            ("sabin", "sabin@metrobus.com", "Sabin", "Poudel"),
            ("nischal", "nischal@metrobus.com", "Nischal", "Rai"),
            ("samriddhi", "samriddhi@metrobus.com", "Samriddhi", "Bista"),
            ("bishal", "bishal@metrobus.com", "Bishal", "Adhikari"),
            ("pratik", "pratik@metrobus.com", "Pratik", "KC"),
            ("sneha", "sneha@metrobus.com", "Sneha", "Maharjan"),
            ("sujan", "sujan@metrobus.com", "Sujan", "Thapa"),
        ]
        for index, item in enumerate(passenger_names, start=1):
            self.create_or_update_user(
                item[0],
                item[1],
                UserRole.PASSENGER,
                item[2],
                item[3],
                phone=f"+97798111000{index:02d}",
            )

        driver_accounts = [
            ("driver1", "driver1@metrobus.com", "Ramesh", "Thapa"),
            ("driver2", "driver2@metrobus.com", "Kamal", "Gurung"),
            ("driver3", "driver3@metrobus.com", "Suresh", "Rai"),
        ]
        for index, item in enumerate(driver_accounts, start=1):
            self.create_or_update_user(
                item[0],
                item[1],
                UserRole.DRIVER,
                item[2],
                item[3],
                phone=f"+977980300000{index}",
            )

        return {
            "admin": User.objects.get(email="admin@metrobus.com"),
            "staff": User.objects.get(email="staff@metrobus.com"),
            "user": User.objects.get(email="user@metrobus.com"),
            "passengers": list(User.objects.filter(role=UserRole.PASSENGER).order_by("email")),
            "drivers": list(User.objects.filter(role=UserRole.DRIVER).order_by("email")),
        }

    def seed_bus_types(self):
        data = [
            ("AC Deluxe", "Comfortable intercity coach with premium reclining seats."),
            ("Tourist Coach", "Tourist-focused coach for scenic long-distance travel."),
            ("Sleeper", "Night coach with sleeper-friendly cabin layout."),
            ("VIP Sofa Seater", "Wide-seat premium coach for executive travel."),
            ("Standard", "Reliable everyday intercity service."),
        ]
        results = {}
        for name, description in data:
            obj, _ = BusType.objects.update_or_create(name=name, defaults={"description": description, "is_active": True})
            results[name] = obj
        return results

    def seed_amenities(self):
        data = [
            ("WiFi", "wifi", "Onboard wireless internet"),
            ("Charging Port", "charging", "USB charging at every seat"),
            ("Air Conditioning", "snow", "Climate-controlled cabin"),
            ("Water Bottle", "cup-straw", "Complimentary bottled water"),
            ("Blanket", "moon-stars", "Fresh blanket for overnight trips"),
            ("CCTV", "camera-video", "Security monitoring"),
            ("GPS Tracking", "geo-alt", "Real-time trip visibility"),
            ("Reclining Seats", "seat-recline", "Comfort-first seating"),
        ]
        results = {}
        for name, icon, description in data:
            obj, _ = Amenity.objects.update_or_create(
                name=name,
                defaults={"icon": icon, "description": description, "is_active": True},
            )
            results[name] = obj
        return results

    def build_layout_rows(self, total_seats, prefix="A"):
        rows = []
        seat_number = 1
        while seat_number <= total_seats:
            row = []
            for _ in range(4):
                if seat_number <= total_seats:
                    row.append(f"{prefix}{seat_number:02d}")
                    seat_number += 1
                else:
                    row.append("")
            rows.append(row)
        return rows

    def seed_layouts(self):
        layouts = [
            {
                "name": "40 Seater Deluxe",
                "code": "DLX40",
                "rows": 10,
                "columns": 4,
                "left_section_columns": 2,
                "right_section_columns": 2,
                "total_seats": 40,
                "layout_json": {"rows": self.build_layout_rows(40, "A")},
            },
            {
                "name": "32 Seater VIP",
                "code": "VIP32",
                "rows": 8,
                "columns": 4,
                "left_section_columns": 2,
                "right_section_columns": 2,
                "total_seats": 32,
                "layout_json": {"rows": self.build_layout_rows(32, "V")},
            },
            {
                "name": "30 Seater Sleeper",
                "code": "SLP30",
                "rows": 8,
                "columns": 4,
                "left_section_columns": 2,
                "right_section_columns": 2,
                "total_seats": 30,
                "layout_json": {"rows": self.build_layout_rows(30, "S")},
            },
        ]
        results = {}
        for item in layouts:
            obj, _ = SeatLayoutTemplate.objects.update_or_create(
                code=item["code"],
                defaults={**item, "is_active": True},
            )
            results[item["code"]] = obj
        return results

    def seed_buses(self, bus_types, amenities, layouts):
        bus_data = [
            ("Metro Deluxe", "BA-01-PA-1001", "AC Deluxe", "DLX40", ["WiFi", "Charging Port", "Air Conditioning", "Water Bottle", "GPS Tracking"]),
            ("Metro Express", "BA-01-PA-1002", "Standard", "DLX40", ["Charging Port", "Air Conditioning", "CCTV"]),
            ("Metro Night Rider", "BA-01-PA-1003", "Sleeper", "SLP30", ["Blanket", "Water Bottle", "GPS Tracking", "Air Conditioning"]),
            ("Metro VIP Coach", "BA-01-PA-1004", "VIP Sofa Seater", "VIP32", ["WiFi", "Charging Port", "Reclining Seats", "Water Bottle"]),
            ("Green Valley Tourist", "GA-02-PA-2044", "Tourist Coach", "DLX40", ["WiFi", "GPS Tracking", "Air Conditioning", "Water Bottle"]),
            ("Himalayan Comfort", "GA-02-PA-2045", "AC Deluxe", "DLX40", ["WiFi", "Charging Port", "Blanket", "Air Conditioning"]),
            ("Pokhara Premium", "GA-02-PA-2046", "VIP Sofa Seater", "VIP32", ["WiFi", "Charging Port", "GPS Tracking", "Reclining Seats"]),
            ("Chitwan Connect", "BA-03-PA-3050", "Standard", "DLX40", ["Charging Port", "CCTV", "GPS Tracking"]),
            ("Butwal Traveller", "LU-01-PA-4051", "Tourist Coach", "DLX40", ["WiFi", "Water Bottle", "Reclining Seats"]),
            ("Eastern Star", "KO-01-PA-5052", "AC Deluxe", "DLX40", ["WiFi", "Air Conditioning", "Charging Port", "GPS Tracking"]),
        ]
        results = []
        for index, (name, number, bus_type_name, layout_code, amenity_names) in enumerate(bus_data, start=1):
            bus, _ = Bus.objects.update_or_create(
                bus_number=number,
                defaults={
                    "bus_name": name,
                    "bus_type": bus_types[bus_type_name],
                    "total_seats": layouts[layout_code].total_seats,
                    "seat_layout_template": layouts[layout_code],
                    "registration_number": f"REG-{index:03d}",
                    "color": "Midnight Navy",
                    "description": f"{name} is configured for dependable premium intercity travel across Nepal.",
                    "status": BusStatus.ACTIVE,
                },
            )
            bus.amenities.set([amenities[item] for item in amenity_names])
            results.append(bus)
        return results

    def seed_routes(self):
        route_data = [
            ("Kathmandu", "Pokhara", "KTM-PKR", Decimal("204"), timedelta(hours=7)),
            ("Pokhara", "Kathmandu", "PKR-KTM", Decimal("204"), timedelta(hours=7)),
            ("Kathmandu", "Chitwan", "KTM-CTW", Decimal("151"), timedelta(hours=5, minutes=30)),
            ("Chitwan", "Kathmandu", "CTW-KTM", Decimal("151"), timedelta(hours=5, minutes=30)),
            ("Chitwan", "Butwal", "CTW-BTL", Decimal("145"), timedelta(hours=4, minutes=30)),
            ("Butwal", "Chitwan", "BTL-CTW", Decimal("145"), timedelta(hours=4, minutes=30)),
            ("Kathmandu", "Butwal", "KTM-BTL", Decimal("265"), timedelta(hours=8, minutes=30)),
            ("Butwal", "Kathmandu", "BTL-KTM", Decimal("265"), timedelta(hours=8, minutes=30)),
            ("Pokhara", "Butwal", "PKR-BTL", Decimal("157"), timedelta(hours=5)),
            ("Biratnagar", "Kathmandu", "BRT-KTM", Decimal("399"), timedelta(hours=11)),
        ]
        results = {}
        for source, destination, code, distance, duration in route_data:
            route, _ = Route.objects.update_or_create(
                route_code=code,
                defaults={
                    "source_city": source,
                    "destination_city": destination,
                    "distance_km": distance,
                    "estimated_duration": duration,
                    "description": f"Premium intercity connection from {source} to {destination}.",
                    "status": RouteStatus.ACTIVE,
                },
            )
            results[code] = route
        return results

    def seed_route_points(self, routes):
        point_data = {
            "KTM-PKR": {
                "boarding": [("Gongabu Bus Park", "Kathmandu", time(6, 0)), ("Kalanki", "Kathmandu", time(6, 20))],
                "dropping": [("Tourist Bus Park", "Pokhara"), ("Lakeside", "Pokhara")],
            },
            "PKR-KTM": {
                "boarding": [("Tourist Bus Park", "Pokhara", time(7, 0)), ("Lakeside", "Pokhara", time(7, 20))],
                "dropping": [("Kalanki", "Kathmandu"), ("Gongabu Bus Park", "Kathmandu")],
            },
            "KTM-CTW": {
                "boarding": [("Koteshwor", "Kathmandu", time(6, 30)), ("Kalanki", "Kathmandu", time(6, 50))],
                "dropping": [("Bharatpur Chowk", "Chitwan"), ("Sauraha", "Chitwan")],
            },
            "CTW-KTM": {
                "boarding": [("Bharatpur Chowk", "Chitwan", time(7, 0)), ("Sauraha", "Chitwan", time(7, 20))],
                "dropping": [("Kalanki", "Kathmandu"), ("Koteshwor", "Kathmandu")],
            },
            "CTW-BTL": {
                "boarding": [("Bharatpur Chowk", "Chitwan", time(9, 0)), ("Sauraha", "Chitwan", time(9, 15))],
                "dropping": [("Bus Park", "Butwal"), ("Traffic Chowk", "Butwal")],
            },
            "BTL-CTW": {
                "boarding": [("Bus Park", "Butwal", time(8, 30)), ("Traffic Chowk", "Butwal", time(8, 45))],
                "dropping": [("Bharatpur Chowk", "Chitwan"), ("Sauraha", "Chitwan")],
            },
            "KTM-BTL": {
                "boarding": [("Kalanki", "Kathmandu", time(5, 45)), ("Thankot", "Kathmandu", time(6, 0))],
                "dropping": [("Bus Park", "Butwal"), ("Traffic Chowk", "Butwal")],
            },
            "BTL-KTM": {
                "boarding": [("Bus Park", "Butwal", time(6, 0)), ("Traffic Chowk", "Butwal", time(6, 20))],
                "dropping": [("Thankot", "Kathmandu"), ("Kalanki", "Kathmandu")],
            },
            "PKR-BTL": {
                "boarding": [("Baglung Bus Park", "Pokhara", time(8, 0)), ("Zero KM", "Pokhara", time(8, 15))],
                "dropping": [("Bus Park", "Butwal"), ("Golpark", "Butwal")],
            },
            "BRT-KTM": {
                "boarding": [("Birat Bus Park", "Biratnagar", time(18, 0)), ("Rani Chowk", "Biratnagar", time(18, 20))],
                "dropping": [("Koteshwor", "Kathmandu"), ("Gongabu Bus Park", "Kathmandu")],
            },
        }
        results = {}
        for code, items in point_data.items():
            route = routes[code]
            boardings = []
            droppings = []
            for order, (name, location, reporting_time) in enumerate(items["boarding"], start=1):
                point, _ = BoardingPoint.objects.update_or_create(
                    route=route,
                    name=name,
                    defaults={
                        "location": location,
                        "reporting_time": reporting_time,
                        "order": order,
                        "is_active": True,
                    },
                )
                boardings.append(point)
            for order, (name, location) in enumerate(items["dropping"], start=1):
                point, _ = DroppingPoint.objects.update_or_create(
                    route=route,
                    name=name,
                    defaults={"location": location, "order": order, "is_active": True},
                )
                droppings.append(point)
            results[code] = {"boarding": boardings, "dropping": droppings}
        return results

    def seed_schedules(self, routes, buses, route_points):
        schedule_data = [
            ("KTM-PKR", buses[0], time(7, 0), Decimal("1800.00")),
            ("PKR-KTM", buses[6], time(7, 30), Decimal("1750.00")),
            ("KTM-CTW", buses[7], time(8, 0), Decimal("1200.00")),
            ("CTW-KTM", buses[1], time(9, 0), Decimal("1150.00")),
            ("CTW-BTL", buses[8], time(11, 0), Decimal("1350.00")),
            ("BTL-CTW", buses[7], time(12, 0), Decimal("1325.00")),
            ("KTM-BTL", buses[8], time(6, 15), Decimal("2100.00")),
            ("BTL-KTM", buses[5], time(6, 30), Decimal("2050.00")),
            ("PKR-BTL", buses[4], time(10, 0), Decimal("1450.00")),
            ("BRT-KTM", buses[2], time(18, 30), Decimal("2800.00")),
            ("KTM-PKR", buses[3], time(21, 0), Decimal("2600.00")),
            ("KTM-BTL", buses[9], time(20, 0), Decimal("2350.00")),
        ]
        results = []
        for route_code, bus, departure_time, base_fare in schedule_data:
            route = routes[route_code]
            arrival_datetime = datetime.combine(timezone.localdate(), departure_time) + route.estimated_duration
            arrival_time = arrival_datetime.time()
            points = route_points[route_code]
            schedule, _ = Schedule.objects.update_or_create(
                route=route,
                bus=bus,
                departure_time=departure_time,
                defaults={
                    "arrival_time": arrival_time,
                    "base_fare": base_fare,
                    "boarding_point": points["boarding"][0],
                    "dropping_point": points["dropping"][0],
                    "status": ScheduleStatus.ACTIVE,
                },
            )
            results.append(schedule)
        return results

    def seed_trips(self, schedules):
        results = []
        today = timezone.localdate()
        for schedule_index, schedule in enumerate(schedules):
            for day_offset in range(1, 6):
                travel_date = today + timedelta(days=day_offset)
                departure_dt = timezone.make_aware(datetime.combine(travel_date, schedule.departure_time))
                arrival_dt = departure_dt + (schedule.route.estimated_duration or timedelta(hours=6))
                status = TripStatus.OPEN
                if day_offset == 5 and schedule_index % 4 == 0:
                    status = TripStatus.SCHEDULED
                trip, _ = Trip.objects.update_or_create(
                    schedule=schedule,
                    travel_date=travel_date,
                    defaults={
                        "route": schedule.route,
                        "bus": schedule.bus,
                        "departure_datetime": departure_dt,
                        "arrival_datetime": arrival_dt,
                        "fare": schedule.base_fare,
                        "available_seats_cache": schedule.bus.total_seats,
                        "status": status,
                    },
                )
                results.append(trip)
        return sorted(results, key=lambda trip: (trip.travel_date, trip.departure_datetime))

    def seed_drivers(self):
        drivers = [
            ("Ramesh Thapa", "+9779801000001", "DL-1001", "Kathmandu", "01-12345", 8),
            ("Kamal Gurung", "+9779801000002", "DL-1002", "Pokhara", "01-12346", 11),
            ("Suresh Rai", "+9779801000003", "DL-1003", "Chitwan", "01-12347", 6),
            ("Dinesh Karki", "+9779801000004", "DL-1004", "Butwal", "01-12348", 9),
            ("Bijay Adhikari", "+9779801000005", "DL-1005", "Biratnagar", "01-12349", 7),
            ("Roshan Maharjan", "+9779801000006", "DL-1006", "Kathmandu", "01-12350", 10),
            ("Prakash Basnet", "+9779801000007", "DL-1007", "Pokhara", "01-12351", 12),
            ("Anil Tamang", "+9779801000008", "DL-1008", "Chitwan", "01-12352", 5),
        ]
        results = []
        for full_name, phone, license_number, address, citizenship, experience in drivers:
            driver, _ = Driver.objects.update_or_create(
                license_number=license_number,
                defaults={
                    "full_name": full_name,
                    "phone": phone,
                    "address": address,
                    "citizenship_number": citizenship,
                    "years_of_experience": experience,
                    "status": StaffStatus.ACTIVE,
                },
            )
            results.append(driver)
        driver_users = {user.get_full_name(): user for user in User.objects.filter(role=UserRole.DRIVER)}
        for driver in results:
            user = driver_users.get(driver.full_name)
            if user:
                driver.user = user
                driver.save(update_fields=["user", "updated_at"])
        return results

    def seed_helpers(self):
        helpers = [
            ("Madan BK", "+9779802000001", "Kathmandu", "02-22345"),
            ("Suman Pariyar", "+9779802000002", "Pokhara", "02-22346"),
            ("Deepak Magar", "+9779802000003", "Chitwan", "02-22347"),
            ("Kiran Ale", "+9779802000004", "Butwal", "02-22348"),
            ("Bipin Limbu", "+9779802000005", "Biratnagar", "02-22349"),
            ("Nabin Shahi", "+9779802000006", "Kathmandu", "02-22350"),
            ("Sagar Khatri", "+9779802000007", "Pokhara", "02-22351"),
            ("Arjun Pun", "+9779802000008", "Chitwan", "02-22352"),
        ]
        results = []
        for full_name, phone, address, citizenship in helpers:
            helper, _ = Helper.objects.update_or_create(
                phone=phone,
                full_name=full_name,
                defaults={
                    "address": address,
                    "citizenship_number": citizenship,
                    "status": StaffStatus.ACTIVE,
                },
            )
            results.append(helper)
        return results

    def seed_assignments(self, trips, drivers, helpers):
        active_trips = [trip for trip in trips if trip.status in {TripStatus.OPEN, TripStatus.SCHEDULED, TripStatus.FULL}]
        for index, trip in enumerate(active_trips):
            DriverHelperAssignment.objects.update_or_create(
                trip=trip,
                defaults={
                    "route": trip.route,
                    "bus": trip.bus,
                    "driver": drivers[index % len(drivers)],
                    "helper": helpers[index % len(helpers)],
                    "remarks": "Auto-assigned for demo operations.",
                },
            )

    def seed_content(self):
        Banner.objects.update_or_create(
            title="Ride Nepal in Premium Comfort",
            defaults={
                "subtitle": "From Kathmandu departures to long-haul night travel.",
                "description": "Metro Bus brings together route search, seat booking, secure payment, and premium passenger support.",
                "primary_button_label": "Search Tickets",
                "primary_button_url": "/bookings/search/",
                "secondary_button_label": "View Offers",
                "secondary_button_url": "/offers/",
                "order": 1,
                "is_active": True,
            },
        )

        offers = [
            ("Weekend Escape Fare", "WEEKEND12", "Save more on Friday and Saturday departures to Pokhara.", Decimal("12.00")),
            ("Student Saver", "STUDENT8", "Discounted premium fares for student travelers on selected routes.", Decimal("8.00")),
            ("Night Coach Bonus", "NIGHT10", "Better pricing on overnight sleeper departures.", Decimal("10.00")),
        ]
        today = timezone.localdate()
        for title, code, description, discount in offers:
            Offer.objects.update_or_create(
                code=code,
                defaults={
                    "title": title,
                    "description": description,
                    "discount_percentage": discount,
                    "valid_from": today - timedelta(days=2),
                    "valid_until": today + timedelta(days=30),
                    "is_active": True,
                },
            )

        faqs = [
            ("How do I confirm a seat booking?", "Choose available seats, complete passenger details, and finish payment to confirm the booking."),
            ("Can I see driver and helper assignment before departure?", "For active trips, Metro Bus stores operational assignment records that admins can review from the dashboard."),
            ("What happens if payment fails?", "The booking remains unconfirmed and the payment record is marked failed or cancelled based on the result."),
            ("Can I print my ticket and invoice?", "Yes. Confirmed bookings generate a ticket and invoice page with print-friendly layouts."),
        ]
        for index, (question, answer) in enumerate(faqs, start=1):
            FAQ.objects.update_or_create(
                question=question,
                defaults={"answer": answer, "order": index, "is_active": True},
            )

        testimonials = [
            ("Sarthak Joshi", "Kathmandu", "Frequent Traveler", 5, "The search and seat selection flow feels much cleaner than the usual bus booking sites."),
            ("Nikita Gurung", "Pokhara", "Weekend Traveler", 5, "The ticket and invoice pages made the booking feel professional and trustworthy."),
            ("Rabin Poudel", "Butwal", "Business Passenger", 4, "Driver assignment visibility and premium route details are great for a demo transport platform."),
            ("Asmita Rai", "Chitwan", "Student", 5, "The design looks polished and I could follow the full booking cycle easily."),
        ]
        for index, item in enumerate(testimonials, start=1):
            Testimonial.objects.update_or_create(
                full_name=item[0],
                review=item[4],
                defaults={
                    "location": item[1],
                    "role_label": item[2],
                    "rating": item[3],
                    "is_featured": index <= 3,
                    "is_active": True,
                },
            )

    def seed_messages(self):
        ContactMessage.objects.filter(subject__startswith="Demo: ").delete()
        demo_messages = [
            ("Aayush Thapa", "aayush@example.com", "+9779811111111", "Demo: Group booking support", "Need help booking 12 seats for a college tour."),
            ("Bina Koirala", "bina@example.com", "+9779822222222", "Demo: Schedule clarification", "Please confirm whether the overnight Butwal trip has blankets."),
            ("Corporate Desk", "travel@company.com", "+9779833333333", "Demo: Partnership inquiry", "Interested in a staff transport package for recurring bookings."),
        ]
        for name, email, phone, subject, message in demo_messages:
            ContactMessage.objects.create(
                name=name,
                email=email,
                phone=phone,
                subject=subject,
                message=message,
            )

    def seed_demo_transactions(self, users, trips):
        BookingSeat.objects.filter(booking__booking_code__startswith="DEMO-BK-").delete()
        Payment.objects.filter(booking__booking_code__startswith="DEMO-BK-").delete()
        Booking.objects.filter(booking_code__startswith="DEMO-BK-").delete()
        Passenger.objects.filter(email__iendswith="@demo.metrobus.local").delete()

        passengers = users["passengers"][:]
        now = timezone.now()
        statuses = [
            BookingStatus.CONFIRMED,
            BookingStatus.PENDING,
            BookingStatus.CANCELLED,
            BookingStatus.FAILED,
            BookingStatus.CONFIRMED,
            BookingStatus.CONFIRMED,
            BookingStatus.PENDING,
            BookingStatus.CONFIRMED,
        ]
        seat_sequences = [["A01", "A02"], ["A03"], ["A04"], ["A05"], ["A06", "A07"], ["V01"], ["A08"], ["S01", "S02"]]

        demo_trips = trips[: len(statuses)]
        for index, (trip, status, seats) in enumerate(zip(demo_trips, statuses, seat_sequences), start=1):
            if index == 1:
                user = users["user"]
            else:
                user = passengers[index % len(passengers)]
            booking = Booking.objects.create(
                user=user,
                trip=trip,
                booking_code=f"DEMO-BK-{index:04d}",
                status=status,
                contact_name=user.get_full_name() or user.username,
                contact_phone=user.phone or f"+9779812300{index:02d}",
                contact_email=user.email,
                notes="Demo seeded booking for presentation.",
                subtotal_amount=trip.fare * len(seats),
                discount_amount=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                total_amount=trip.fare * len(seats),
                expires_at=now + timedelta(minutes=15),
                confirmed_at=now if status == BookingStatus.CONFIRMED else None,
            )

            for seat_index, seat_number in enumerate(seats, start=1):
                passenger = Passenger.objects.create(
                    full_name=f"{booking.contact_name} Passenger {seat_index}",
                    phone=booking.contact_phone,
                    email=f"passenger{index}{seat_index}@demo.metrobus.local",
                    gender="",
                    id_type="Citizenship",
                    id_number=f"DEMO-ID-{index:03d}-{seat_index}",
                )
                BookingSeat.objects.create(
                    booking=booking,
                    trip=trip,
                    passenger=passenger,
                    seat_number=seat_number,
                    seat_fare=trip.fare,
                )

            payment_status = {
                BookingStatus.CONFIRMED: PaymentStatus.SUCCESS,
                BookingStatus.PENDING: PaymentStatus.PENDING,
                BookingStatus.CANCELLED: PaymentStatus.CANCELLED,
                BookingStatus.FAILED: PaymentStatus.FAILED,
            }[status]

            payment = Payment.objects.create(
                booking=booking,
                provider=PaymentProvider.KHALTI,
                amount=booking.total_amount,
                status=payment_status,
                payment_reference=f"KHALTI-DEMO-{index:04d}",
                pidx=f"demo-pidx-{index:04d}",
                transaction_id=f"demo-txn-{index:04d}" if payment_status == PaymentStatus.SUCCESS else "",
                payment_method="Khalti",
                paid_at=now if payment_status == PaymentStatus.SUCCESS else None,
                raw_response={"seeded": True, "status": payment_status},
            )
            if payment.status == PaymentStatus.SUCCESS:
                issue_documents_for_booking(booking)

        for trip in demo_trips:
            refresh_trip_available_seats(trip)

    def seed_notifications(self, users):
        Notification.objects.filter(title__startswith="Demo: ").delete()
        notifications = [
            (users["admin"], "Demo: Revenue snapshot ready", "Today's dashboard demo data has been refreshed.", NotificationType.INFO, "/dashboard/reports/"),
            (users["staff"], "Demo: Trips need review", "Upcoming assignments and active trips are ready for inspection.", NotificationType.WARNING, "/dashboard/assignments/"),
            (users["user"], "Demo: Your ticket is ready", "Visit booking history to open your confirmed demo booking.", NotificationType.SUCCESS, "/accounts/bookings/"),
        ]
        for user, title, message, notification_type, action_url in notifications:
            Notification.objects.create(
                user=user,
                title=title,
                message=message,
                notification_type=notification_type,
                is_read=False,
                action_url=action_url,
            )
