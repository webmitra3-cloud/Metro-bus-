from django.utils.crypto import get_random_string


def generate_booking_code() -> str:
    return f"MB-{get_random_string(8, allowed_chars='ABCDEFGHJKLMNPQRSTUVWXYZ23456789')}"
