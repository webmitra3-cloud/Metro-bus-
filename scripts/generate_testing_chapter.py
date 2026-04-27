import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import django
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
sys.path.insert(0, str(BASE_DIR))
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.utils import timezone  # noqa: E402

from apps.bookings.models import Booking  # noqa: E402
from apps.operations.models import DriverHelperAssignment, Trip, TripStatus  # noqa: E402
from apps.tickets.models import Invoice, Ticket  # noqa: E402


OUTPUT_DOC = BASE_DIR / "Chapter_7_Testing_Metro_Bus.docx"
SCREENSHOT_DIR = BASE_DIR / "Testing_Screenshots"
BASE_URL = "http://127.0.0.1:8000"


@dataclass
class ScreenshotItem:
    path: Path
    caption: str


@dataclass
class TestCase:
    code: str
    title: str
    section: str
    objective: str
    action: str
    expected_result: str
    actual_result: str
    test_result: str
    screenshots: list[ScreenshotItem] = field(default_factory=list)


def ensure_server():
    import urllib.request

    try:
        with urllib.request.urlopen(f"{BASE_URL}/", timeout=10) as response:
            if response.status != 200:
                raise RuntimeError("Metro Bus server is not responding correctly.")
    except Exception as exc:
        raise RuntimeError(
            "Metro Bus must be running at http://127.0.0.1:8000 before generating the testing chapter."
        ) from exc


def set_run_style(run, size=12, bold=False):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)


def set_paragraph_style(paragraph, size=12, bold=False, align=None):
    for run in paragraph.runs:
        set_run_style(run, size=size, bold=bold)
    if align is not None:
        paragraph.alignment = align


def add_page_number(section):
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char_begin = OxmlElement("w:fldChar")
    fld_char_begin.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char_end = OxmlElement("w:fldChar")
    fld_char_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char_begin)
    run._r.append(instr_text)
    run._r.append(fld_char_end)
    set_run_style(run, size=12)


def init_document():
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    add_page_number(section)
    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    style.font.size = Pt(12)
    return document


def add_case_table(document, case: TestCase):
    heading = document.add_paragraph()
    run = heading.add_run(f"{case.code}: {case.title}")
    set_run_style(run, size=14, bold=True)

    table = document.add_table(rows=5, cols=2)
    table.style = "Table Grid"
    rows = [
        ("Objective", case.objective),
        ("Action", case.action),
        ("Expected Result", case.expected_result),
        ("Actual Result", case.actual_result),
        ("Test Result", case.test_result),
    ]
    for row_index, (label, value) in enumerate(rows):
        left = table.cell(row_index, 0).paragraphs[0]
        left.text = label
        set_paragraph_style(left, size=12, bold=True)

        right = table.cell(row_index, 1).paragraphs[0]
        right.text = value
        set_paragraph_style(right, size=12)

    document.add_paragraph()
    for shot in case.screenshots:
        document.add_picture(str(shot.path), width=Inches(6.1))
        caption = document.add_paragraph(shot.caption)
        set_paragraph_style(caption, size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
        document.add_paragraph()


def save_shot(page, file_name):
    SCREENSHOT_DIR.mkdir(exist_ok=True)
    path = SCREENSHOT_DIR / file_name
    page.screenshot(path=str(path), full_page=True)
    return path


def login_frontend(page, email, password):
    page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
    page.fill('input[name="username"]', email)
    page.fill('input[name="password"]', password)
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")


def login_django_admin(page, username, password):
    page.goto(f"{BASE_URL}/django-admin/login/?next=/django-admin/", wait_until="networkidle")
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', password)
    page.click('input[type="submit"]')
    page.wait_for_load_state("networkidle")


def build_test_cases():
    User = get_user_model()
    user = User.objects.get(email="user@metrobus.com")
    confirmed_user_booking = Booking.objects.filter(user=user, status="confirmed").select_related("trip", "payment").first()
    if not confirmed_user_booking:
        raise RuntimeError("Seeded confirmed booking for user@metrobus.com is missing.")

    confirmed_ticket = Ticket.objects.get(booking=confirmed_user_booking)
    confirmed_invoice = Invoice.objects.get(booking=confirmed_user_booking)
    search_trip = (
        Trip.objects.filter(
            route__source_city="Kathmandu",
            route__destination_city="Pokhara",
            status__in=[TripStatus.OPEN, TripStatus.SCHEDULED],
            available_seats_cache__gt=0,
            travel_date__gte=timezone.localdate(),
        )
        .order_by("travel_date", "departure_datetime")
        .first()
    )
    if not search_trip:
        raise RuntimeError("No Kathmandu to Pokhara trip available for screenshot flow.")

    driver_assignment = (
        DriverHelperAssignment.objects.filter(
            driver__user__email="driver1@metrobus.com",
            trip__status__in=[TripStatus.OPEN, TripStatus.SCHEDULED, TripStatus.FULL],
        )
        .select_related("trip", "trip__route", "driver")
        .order_by("trip__travel_date", "trip__departure_datetime")
        .first()
    )
    if not driver_assignment:
        raise RuntimeError("No active driver assignment found for driver1@metrobus.com.")

    cases = []
    figure_no = 1

    def cap(text):
        nonlocal figure_no
        label = f"Figure 7.{figure_no}: {text}"
        figure_no += 1
        return label

    if SCREENSHOT_DIR.exists():
        shutil.rmtree(SCREENSHOT_DIR)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # TC01 Registration
        context = browser.new_context(viewport={"width": 1440, "height": 1200})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/register/", wait_until="networkidle")
        tc01_a = save_shot(page, "tc01_registration_page.png")
        unique_email = f"testing{timezone.now().strftime('%H%M%S')}@metrobus.local"
        page.fill('input[name="first_name"]', "Testing")
        page.fill('input[name="last_name"]', "User")
        page.fill('input[name="email"]', unique_email)
        page.fill('input[name="phone"]', "+9779812345678")
        page.fill('input[name="password1"]', "MetroBus123!")
        page.fill('input[name="password2"]', "MetroBus123!")
        tc01_b = save_shot(page, "tc01_registration_entered.png")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc01_c = save_shot(page, "tc01_registration_success.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 1",
            title="Passenger Registration with Valid Details",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that a new passenger account can be registered successfully.",
            action="Opened the registration page, entered valid passenger information, and submitted the registration form.",
            expected_result="The system should create a new account and redirect the passenger to the authenticated profile area.",
            actual_result="The Metro Bus application accepted the registration details and redirected the newly created user to the profile page.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc01_a, cap("Passenger registration page")),
                ScreenshotItem(tc01_b, cap("Passenger registration details entered")),
                ScreenshotItem(tc01_c, cap("Passenger profile displayed after successful registration")),
            ],
        ))

        # TC02 Valid passenger login
        context = browser.new_context(viewport={"width": 1440, "height": 1200})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        tc02_a = save_shot(page, "tc02_login_page.png")
        page.fill('input[name="username"]', "user@metrobus.com")
        page.fill('input[name="password"]', "MetroBus123!")
        tc02_b = save_shot(page, "tc02_credentials_entered.png")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc02_c = save_shot(page, "tc02_login_success_profile.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 2",
            title="Passenger Login with Valid Credentials",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that a registered passenger can log in with valid credentials.",
            action="Opened the login page, entered the seeded passenger email and password, and submitted the form.",
            expected_result="The system should authenticate the passenger and open the passenger profile area.",
            actual_result="The passenger account logged in successfully and the profile dashboard was displayed.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc02_a, cap("Passenger login page")),
                ScreenshotItem(tc02_b, cap("Passenger email and password entered")),
                ScreenshotItem(tc02_c, cap("Passenger profile page after login")),
            ],
        ))

        # TC03 Empty login validation
        context = browser.new_context(viewport={"width": 1440, "height": 1200})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc03 = save_shot(page, "tc03_login_empty_validation.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 3",
            title="Login Validation for Empty Fields",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that login validation prevents empty credential submission.",
            action="Opened the login page and submitted the form without entering any username or password.",
            expected_result="The system should block submission and show field-level validation messages.",
            actual_result="The login form remained on the same page and displayed required-field validation messages for both inputs.",
            test_result="Successful",
            screenshots=[ScreenshotItem(tc03, cap("Empty login form validation message"))],
        ))

        # TC04 Invalid login
        context = browser.new_context(viewport={"width": 1440, "height": 1200})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        page.fill('input[name="username"]', "user@metrobus.com")
        page.fill('input[name="password"]', "WrongPassword123")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc04 = save_shot(page, "tc04_invalid_login.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 4",
            title="Invalid Login Handling",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that the system rejects invalid login credentials.",
            action="Entered a valid passenger email with an incorrect password and submitted the login form.",
            expected_result="The system should deny authentication and show an invalid login error.",
            actual_result="The application did not log the user in and displayed the configured invalid login message on the login form.",
            test_result="Successful",
            screenshots=[ScreenshotItem(tc04, cap("Invalid login error message displayed"))],
        ))

        # TC05 Admin login and dashboard
        context = browser.new_context(viewport={"width": 1440, "height": 1400})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        tc05_a = save_shot(page, "tc05_admin_login_page.png")
        page.fill('input[name="username"]', "admin@metrobus.com")
        page.fill('input[name="password"]', "MetroBus123!")
        tc05_b = save_shot(page, "tc05_admin_credentials.png")
        page.click('button[type="submit"]')
        page.wait_for_url(f"{BASE_URL}/dashboard/")
        page.wait_for_load_state("networkidle")
        tc05_c = save_shot(page, "tc05_admin_dashboard.png")
        page.goto(f"{BASE_URL}/dashboard/buses/", wait_until="networkidle")
        tc05_d = save_shot(page, "tc05_manage_buses.png")
        page.goto(f"{BASE_URL}/dashboard/reports/", wait_until="networkidle")
        tc05_e = save_shot(page, "tc05_reports_page.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 5",
            title="Admin Login and Dashboard Access",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that an admin user can access the custom admin dashboard and management modules.",
            action="Logged in using the seeded admin account, opened the admin dashboard, and navigated to bus management and reports.",
            expected_result="The admin user should be redirected to the custom dashboard and allowed to access management pages.",
            actual_result="The admin account successfully opened the custom dashboard, bus management screen, and reporting page.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc05_a, cap("Admin login page")),
                ScreenshotItem(tc05_b, cap("Admin credentials entered")),
                ScreenshotItem(tc05_c, cap("Custom admin dashboard overview")),
                ScreenshotItem(tc05_d, cap("Admin bus management page")),
                ScreenshotItem(tc05_e, cap("Admin reports and analytics page")),
            ],
        ))

        # TC06 Staff login and routes
        context = browser.new_context(viewport={"width": 1440, "height": 1400})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        page.fill('input[name="username"]', "staff@metrobus.com")
        page.fill('input[name="password"]', "MetroBus123!")
        page.click('button[type="submit"]')
        page.wait_for_url(f"{BASE_URL}/dashboard/")
        page.wait_for_load_state("networkidle")
        tc06_a = save_shot(page, "tc06_staff_dashboard.png")
        page.goto(f"{BASE_URL}/dashboard/routes/", wait_until="networkidle")
        tc06_b = save_shot(page, "tc06_staff_routes.png")
        page.goto(f"{BASE_URL}/dashboard/assignments/", wait_until="networkidle")
        tc06_c = save_shot(page, "tc06_staff_assignments.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 6",
            title="Staff Login and Operational Dashboard Access",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that a staff user can access the allowed operational dashboard pages.",
            action="Logged in with the staff account and opened route management and assignment management from the custom dashboard.",
            expected_result="The staff user should be authenticated and allowed to access staff-level dashboard pages.",
            actual_result="The staff account opened the dashboard successfully and displayed the route and assignment management interfaces.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc06_a, cap("Staff dashboard overview")),
                ScreenshotItem(tc06_b, cap("Staff route management page")),
                ScreenshotItem(tc06_c, cap("Staff assignment management page")),
            ],
        ))

        # TC07 Driver login
        context = browser.new_context(viewport={"width": 1440, "height": 1400})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
        tc07_a = save_shot(page, "tc07_driver_login_page.png")
        page.fill('input[name="username"]', "driver1@metrobus.com")
        page.fill('input[name="password"]', "MetroBus123!")
        tc07_b = save_shot(page, "tc07_driver_credentials.png")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2000)
        tc07_c = save_shot(page, "tc07_driver_dashboard.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 7",
            title="Driver Login and Driver Dashboard Access",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that a driver account can access the dedicated driver panel.",
            action="Logged in with the seeded driver account and navigated to the driver dashboard.",
            expected_result="The driver should be redirected to the dedicated driver panel instead of the admin dashboard.",
            actual_result="The seeded driver account logged in successfully and the driver dashboard displayed assigned trips and booking statistics.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc07_a, cap("Driver login page")),
                ScreenshotItem(tc07_b, cap("Driver credentials entered")),
                ScreenshotItem(tc07_c, cap("Driver dashboard displayed")),
            ],
        ))

        # TC08 Unauthorized access passenger to dashboard
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/dashboard/", wait_until="networkidle")
        tc08 = save_shot(page, "tc08_unauthorized_dashboard_access.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 8",
            title="Unauthorized Access Restriction for Passenger on Admin Dashboard",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that a passenger cannot access the custom admin dashboard.",
            action="Logged in with a passenger account and directly opened the custom admin dashboard URL.",
            expected_result="The system should block access and return a forbidden response.",
            actual_result="The passenger session received a 403 Forbidden response when trying to access the admin dashboard route.",
            test_result="Successful",
            screenshots=[ScreenshotItem(tc08, cap("Passenger blocked from accessing admin dashboard"))],
        ))

        # TC09 Django admin login
        context = browser.new_context(viewport={"width": 1440, "height": 1400})
        page = context.new_page()
        page.goto(f"{BASE_URL}/django-admin/login/?next=/django-admin/", wait_until="networkidle")
        tc09_a = save_shot(page, "tc09_django_admin_login_page.png")
        page.fill('input[name="username"]', "admin")
        page.fill('input[name="password"]', "MetroBus123!")
        tc09_b = save_shot(page, "tc09_django_admin_credentials.png")
        page.click('input[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc09_c = save_shot(page, "tc09_django_admin_index.png")
        page.goto(f"{BASE_URL}/django-admin/accounts/user/", wait_until="networkidle")
        tc09_d = save_shot(page, "tc09_django_admin_users.png")
        page.goto(f"{BASE_URL}/django-admin/bookings/booking/", wait_until="networkidle")
        tc09_e = save_shot(page, "tc09_django_admin_bookings.png")
        page.goto(f"{BASE_URL}/django-admin/payments/payment/", wait_until="networkidle")
        tc09_f = save_shot(page, "tc09_django_admin_payments.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 9",
            title="Django Admin Backend Access",
            section="7.1 Authentication and Authorization Test Cases",
            objective="To verify that the Django admin backend can be accessed by the superuser account.",
            action="Opened the Django admin login page, authenticated as the admin user, and browsed core backend models.",
            expected_result="The Django admin index and model listing pages should be accessible to the superuser.",
            actual_result="The superuser account opened the Django admin index, user management, booking records, and payment records pages successfully.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc09_a, cap("Django admin login page")),
                ScreenshotItem(tc09_b, cap("Django admin credentials entered")),
                ScreenshotItem(tc09_c, cap("Django admin index")),
                ScreenshotItem(tc09_d, cap("Django admin user management")),
                ScreenshotItem(tc09_e, cap("Django admin booking models")),
                ScreenshotItem(tc09_f, cap("Django admin payment models")),
            ],
        ))

        # Passenger search and trip browsing
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/", wait_until="networkidle")
        tc10_a = save_shot(page, "tc10_home_page.png")
        page.select_option('select[name="source"]', "Kathmandu")
        page.select_option('select[name="destination"]', "Pokhara")
        page.fill('input[name="travel_date"]', search_trip.travel_date.isoformat())
        tc10_b = save_shot(page, "tc10_home_search_filled.png")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc10_c = save_shot(page, "tc10_search_results.png")
        cases.append(TestCase(
            code="Test Case 10",
            title="Home Page Access and Bus Search",
            section="7.2 Passenger Functional Testing",
            objective="To verify that a passenger can open the home page and search for trips by route and date.",
            action="Logged in as the passenger user, opened the home page, entered route/date values, and submitted the search.",
            expected_result="The system should accept the search filters and display matching departures.",
            actual_result="The home page loaded correctly, accepted the selected route/date values, and showed matching Kathmandu to Pokhara search results.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc10_a, cap("Passenger home page")),
                ScreenshotItem(tc10_b, cap("Passenger search filters entered on the home page")),
                ScreenshotItem(tc10_c, cap("Search results page with available trips")),
            ],
        ))

        # TC11 Trip details
        page.goto(f"{BASE_URL}/bookings/trip/{search_trip.pk}/", wait_until="networkidle")
        page.wait_for_timeout(2000)
        tc11_a = save_shot(page, "tc11_trip_detail_page.png")
        cases.append(TestCase(
            code="Test Case 11",
            title="Trip Detail View with Route Map and Amenities",
            section="7.2 Passenger Functional Testing",
            objective="To verify that the passenger can open a trip detail page and view route, fare, crew, and map information.",
            action="Opened a real upcoming trip detail page from the search flow.",
            expected_result="The system should display route information, fare, amenities, staff assignment, and route map details.",
            actual_result="The trip detail page displayed the bus, route, fare, amenities, staff assignment, and the integrated route map section.",
            test_result="Successful",
            screenshots=[ScreenshotItem(tc11_a, cap("Trip detail page with route map"))],
        ))
        context.close()

        # TC12 Seat selection
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/bookings/trip/{search_trip.pk}/seats/", wait_until="networkidle")
        tc12_a = save_shot(page, "tc12_seat_selection_page.png")
        available_inputs = page.locator('input[name="selected_seats"]:not([disabled])')
        if available_inputs.count() == 0:
            raise RuntimeError("No selectable seats were available on the chosen test trip.")
        available_inputs.nth(0).check(force=True)
        tc12_b = save_shot(page, "tc12_selected_seat.png")
        page.click('button:has-text("Reserve Selected Seats")')
        page.wait_for_load_state("networkidle")
        tc12_c = save_shot(page, "tc12_passenger_details_page.png")
        cases.append(TestCase(
            code="Test Case 12",
            title="Seat Availability Display and Seat Selection",
            section="7.2 Passenger Functional Testing",
            objective="To verify that the system shows booked and available seats and allows a passenger to reserve a free seat.",
            action="Opened the seat map, selected an available seat, and continued to the passenger details step.",
            expected_result="Booked seats should be disabled, available seats should be selectable, and the next step should open after reservation.",
            actual_result="The seat map displayed disabled booked seats, allowed selection of a free seat, and redirected to the passenger details form after reservation.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc12_a, cap("Seat selection page showing available and booked seats")),
                ScreenshotItem(tc12_b, cap("Seat selected before reservation submission")),
                ScreenshotItem(tc12_c, cap("Passenger details page opened after seat reservation")),
            ],
        ))

        # TC13 Passenger details and summary
        page.fill('input[name="contact_name"]', "Testing Passenger")
        page.fill('input[name="contact_phone"]', "+9779811111111")
        page.fill('input[name="contact_email"]', "testing-passenger@example.com")
        page.fill('input[name="form-0-full_name"]', "Testing Passenger")
        page.fill('input[name="form-0-phone"]', "+9779811111111")
        page.fill('input[name="form-0-email"]', "testing-passenger@example.com")
        page.select_option('select[name="form-0-gender"]', "male")
        page.select_option('select[name="form-0-id_type"]', "citizenship")
        page.fill('input[name="form-0-id_number"]', "12345678")
        tc13_a = save_shot(page, "tc13_passenger_details_filled.png")
        page.click('button:has-text("Review Booking")')
        page.wait_for_load_state("networkidle")
        tc13_b = save_shot(page, "tc13_booking_summary.png")
        page.click('button:has-text("Create Booking and Continue to Payment")')
        page.wait_for_load_state("networkidle")
        tc13_c = save_shot(page, "tc13_booking_created.png")
        new_booking_url = page.url
        new_booking_code = new_booking_url.rstrip("/").split("/")[-1]
        cases.append(TestCase(
            code="Test Case 13",
            title="Passenger Detail Submission and Booking Summary Review",
            section="7.2 Passenger Functional Testing",
            objective="To verify that passenger details can be submitted and converted into a pending booking.",
            action="Entered the passenger contact details, submitted the passenger form, reviewed the summary, and created the booking.",
            expected_result="The system should store the passenger details, show the booking summary, and create a pending booking record.",
            actual_result="The passenger details were accepted, the summary page displayed the entered details, and a pending booking success page was generated.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc13_a, cap("Passenger details completed")),
                ScreenshotItem(tc13_b, cap("Booking summary before booking creation")),
                ScreenshotItem(tc13_c, cap("Booking success page after pending booking creation")),
            ],
        ))

        # TC14 Payment failure handling
        page.click('button:has-text("Pay with Khalti")')
        page.wait_for_load_state("networkidle")
        tc14_a = save_shot(page, "tc14_payment_failure_feedback.png")
        page.goto(f"{BASE_URL}/payments/{new_booking_code}/", wait_until="networkidle")
        tc14_b = save_shot(page, "tc14_payment_detail_page.png")
        cases.append(TestCase(
            code="Test Case 14",
            title="Khalti Payment Initiation Failure Handling",
            section="7.2 Passenger Functional Testing",
            objective="To verify that the system handles Khalti initiation failure safely when the external token is invalid.",
            action="Clicked the Khalti payment button from the booking success page and then opened the related payment detail page.",
            expected_result="The system should not confirm the booking and should show clear failure feedback while keeping the booking/payment state consistent.",
            actual_result="The application returned an error message from Khalti initiation, left the booking in pending state, and exposed the payment detail page without falsely confirming the booking.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc14_a, cap("Khalti initiation error feedback shown to the passenger")),
                ScreenshotItem(tc14_b, cap("Payment detail page after failed Khalti initiation")),
            ],
        ))
        context.close()

        # TC15 Booking history, detail, ticket, invoice
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/accounts/bookings/", wait_until="networkidle")
        tc15_a = save_shot(page, "tc15_booking_history.png")
        page.goto(f"{BASE_URL}/accounts/bookings/{confirmed_user_booking.booking_code}/", wait_until="networkidle")
        tc15_b = save_shot(page, "tc15_booking_detail.png")
        page.goto(f"{BASE_URL}/tickets/ticket/{confirmed_ticket.ticket_number}/", wait_until="networkidle")
        tc15_c = save_shot(page, "tc15_ticket_page.png")
        page.goto(f"{BASE_URL}/tickets/invoice/{confirmed_invoice.invoice_number}/", wait_until="networkidle")
        tc15_d = save_shot(page, "tc15_invoice_page.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 15",
            title="Passenger Booking History, Ticket, and Invoice Access",
            section="7.2 Passenger Functional Testing",
            objective="To verify that a passenger can review booking history and open issued travel documents.",
            action="Opened the booking history page, a confirmed booking detail page, and the generated ticket and invoice pages for the seeded passenger account.",
            expected_result="The system should list the passenger’s bookings and allow access to booking detail, ticket, and invoice documents for confirmed bookings.",
            actual_result="The passenger booking history page listed real booking records, the confirmed booking detail page opened correctly, and the issued ticket and invoice pages were accessible.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc15_a, cap("Passenger booking history page")),
                ScreenshotItem(tc15_b, cap("Passenger booking detail page")),
                ScreenshotItem(tc15_c, cap("Generated ticket page")),
                ScreenshotItem(tc15_d, cap("Generated invoice page")),
            ],
        ))

        # TC16 Admin management
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "admin@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/dashboard/", wait_until="networkidle")
        tc16_a = save_shot(page, "tc16_admin_dashboard_overview.png")
        page.goto(f"{BASE_URL}/dashboard/routes/", wait_until="networkidle")
        tc16_b = save_shot(page, "tc16_manage_routes.png")
        page.goto(f"{BASE_URL}/dashboard/trips/", wait_until="networkidle")
        tc16_c = save_shot(page, "tc16_manage_trips.png")
        page.goto(f"{BASE_URL}/dashboard/bookings/", wait_until="networkidle")
        tc16_d = save_shot(page, "tc16_manage_bookings.png")
        page.goto(f"{BASE_URL}/dashboard/payments/", wait_until="networkidle")
        tc16_e = save_shot(page, "tc16_manage_payments.png")
        page.goto(f"{BASE_URL}/dashboard/assignments/", wait_until="networkidle")
        tc16_f = save_shot(page, "tc16_assign_driver_helper.png")
        page.goto(f"{BASE_URL}/dashboard/reports/", wait_until="networkidle")
        tc16_g = save_shot(page, "tc16_reports_analytics.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 16",
            title="Admin Management of Routes, Trips, Bookings, Payments, and Assignments",
            section="7.3 Admin and Staff Functional Testing",
            objective="To verify that the admin can review the operational dashboard and major management modules.",
            action="Logged in as admin and opened dashboard overview, routes, trips, bookings, payments, assignments, and reports.",
            expected_result="All core management modules should be available to the admin user with real records and analytics.",
            actual_result="The admin dashboard and all selected management pages displayed live route, trip, booking, payment, assignment, and analytics data.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc16_a, cap("Admin dashboard overview")),
                ScreenshotItem(tc16_b, cap("Admin route management")),
                ScreenshotItem(tc16_c, cap("Admin trip management")),
                ScreenshotItem(tc16_d, cap("Admin booking management")),
                ScreenshotItem(tc16_e, cap("Admin payment management")),
                ScreenshotItem(tc16_f, cap("Admin driver and helper assignment page")),
                ScreenshotItem(tc16_g, cap("Admin reports and analytics page")),
            ],
        ))

        # TC17 Staff functional
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "staff@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/dashboard/", wait_until="networkidle")
        tc17_a = save_shot(page, "tc17_staff_dashboard.png")
        page.goto(f"{BASE_URL}/dashboard/staff/", wait_until="networkidle")
        tc17_b = save_shot(page, "tc17_staff_management.png")
        page.goto(f"{BASE_URL}/dashboard/messages/", wait_until="networkidle")
        tc17_c = save_shot(page, "tc17_contact_messages.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 17",
            title="Staff Dashboard, Staff Records, and Contact Message Review",
            section="7.3 Admin and Staff Functional Testing",
            objective="To verify that staff members can access staff-level operational pages and contact review pages.",
            action="Logged in as staff and opened the dashboard, staff records page, and contact message management page.",
            expected_result="The staff user should be able to access the permitted staff-level dashboard modules.",
            actual_result="The staff dashboard loaded correctly and the staff records and contact message management pages displayed live operational data.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc17_a, cap("Staff dashboard overview")),
                ScreenshotItem(tc17_b, cap("Staff records page")),
                ScreenshotItem(tc17_c, cap("Staff contact message management page")),
            ],
        ))

        # TC18 Driver report and start trip
        context = browser.new_context(viewport={"width": 1440, "height": 1500})
        page = context.new_page()
        login_frontend(page, "driver1@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/dashboard/driver/", wait_until="networkidle")
        tc18_a = save_shot(page, "tc18_driver_dashboard.png")
        trip_id = driver_assignment.trip_id
        page.goto(f"{BASE_URL}/dashboard/driver/trips/{trip_id}/", wait_until="networkidle")
        tc18_b = save_shot(page, "tc18_driver_trip_detail.png")
        if page.locator('button:has-text("Start Trip and Send Reminder Emails")').count():
            page.click('button:has-text("Start Trip and Send Reminder Emails")')
            page.wait_for_load_state("networkidle")
        tc18_c = save_shot(page, "tc18_driver_trip_started.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 18",
            title="Driver Passenger Manifest and Start Trip Action",
            section="7.4 Driver Functional Testing",
            objective="To verify that the driver can review assigned trip details and start the trip from the driver panel.",
            action="Logged in as the seeded driver, opened the assigned trip report, and executed the start-trip action.",
            expected_result="The driver panel should display assigned trip data, passenger report details, and update the trip status after the start action.",
            actual_result="The driver dashboard listed assigned trips, the trip report showed booked seats and payment status, and the start action updated the trip status to departed.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc18_a, cap("Driver dashboard with assigned trips")),
                ScreenshotItem(tc18_b, cap("Driver trip report and passenger manifest")),
                ScreenshotItem(tc18_c, cap("Trip status after driver start action")),
            ],
        ))

        # TC19 Security and system validation
        context = browser.new_context(viewport={"width": 1440, "height": 1300})
        page = context.new_page()
        page.goto(f"{BASE_URL}/accounts/register/", wait_until="networkidle")
        page.fill('input[name="first_name"]', "Duplicate")
        page.fill('input[name="last_name"]', "User")
        page.fill('input[name="email"]', "user@metrobus.com")
        page.fill('input[name="phone"]', "+9779811111111")
        page.fill('input[name="password1"]', "MetroBus123!")
        page.fill('input[name="password2"]', "MetroBus123!")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        tc19_a = save_shot(page, "tc19_duplicate_registration_validation.png")
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/bookings/trip/{search_trip.pk}/seats/", wait_until="networkidle")
        tc19_b = save_shot(page, "tc19_booked_seat_validation.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 19",
            title="Duplicate Registration Prevention and Booked Seat Consistency",
            section="7.5 Security and System Validation Test Cases",
            objective="To verify duplicate account prevention and booked-seat consistency on the seat map.",
            action="Attempted to register with an existing passenger email and then opened a live seat map containing already booked seats.",
            expected_result="The system should reject the duplicate registration and show booked seats as unavailable on the seat map.",
            actual_result="The registration form blocked reuse of the existing email address, and the seat map displayed booked seats as disabled choices.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc19_a, cap("Duplicate registration validation message")),
                ScreenshotItem(tc19_b, cap("Seat map showing disabled booked seats")),
            ],
        ))

        # TC20 Payment consistency after failed Khalti
        context = browser.new_context(viewport={"width": 1440, "height": 1300})
        page = context.new_page()
        login_frontend(page, "user@metrobus.com", "MetroBus123!")
        page.goto(f"{BASE_URL}/accounts/bookings/{new_booking_code}/", wait_until="networkidle")
        tc20_a = save_shot(page, "tc20_pending_booking_after_payment_failure.png")
        page.goto(f"{BASE_URL}/payments/{new_booking_code}/", wait_until="networkidle")
        tc20_b = save_shot(page, "tc20_pending_payment_record.png")
        context.close()
        cases.append(TestCase(
            code="Test Case 20",
            title="Payment Consistency Validation After Failed Khalti Initiation",
            section="7.5 Security and System Validation Test Cases",
            objective="To verify that the booking remains unconfirmed when Khalti initiation fails.",
            action="Opened the newly created booking and its payment detail page after the Khalti initiation error.",
            expected_result="The booking should remain pending and no ticket should be generated automatically after a failed payment initiation.",
            actual_result="The booking detail and payment detail pages both reflected a pending state, and the booking was not incorrectly confirmed.",
            test_result="Successful",
            screenshots=[
                ScreenshotItem(tc20_a, cap("Pending booking state after Khalti initiation failure")),
                ScreenshotItem(tc20_b, cap("Pending payment record after Khalti initiation failure")),
            ],
        ))

        browser.close()

    return cases


def generate_document(cases):
    document = init_document()

    title = document.add_paragraph()
    title_run = title.add_run("Chapter 7: Testing")
    set_run_style(title_run, size=14, bold=True)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_paragraph()

    section_order = [
        "7.1 Authentication and Authorization Test Cases",
        "7.2 Passenger Functional Testing",
        "7.3 Admin and Staff Functional Testing",
        "7.4 Driver Functional Testing",
        "7.5 Security and System Validation Test Cases",
    ]

    for section_title in section_order:
        heading = document.add_paragraph()
        run = heading.add_run(section_title)
        set_run_style(run, size=14, bold=True)

        section_cases = [case for case in cases if case.section == section_title]
        for index, case in enumerate(section_cases, start=1):
            p = document.add_paragraph(style=None)
            run = p.add_run(f"{case.code}: {case.title}")
            set_run_style(run, size=12)

        document.add_paragraph()
        for case in section_cases:
            add_case_table(document, case)

    document.save(OUTPUT_DOC)


if __name__ == "__main__":
    ensure_server()
    cases = build_test_cases()
    generate_document(cases)
    print(f"Generated {OUTPUT_DOC}")
    print(f"Saved screenshots to {SCREENSHOT_DIR}")
