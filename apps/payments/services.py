import json
from decimal import Decimal
from urllib import error, request

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import BookingStatus
from apps.tickets.services import issue_documents_for_booking

from .models import Payment, PaymentLog, PaymentProvider, PaymentStatus


class KhaltiAPIError(Exception):
    pass


def _khalti_headers():
    secret_key = settings.KHALTI_CONFIG.get("secret_key")
    return {
        "Authorization": f"Key {secret_key}",
        "Content-Type": "application/json",
    }


def _post_json(url: str, payload: dict) -> dict:
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_khalti_headers(),
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise KhaltiAPIError(f"Khalti HTTP error {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise KhaltiAPIError(f"Khalti connection error: {exc.reason}") from exc


def get_or_create_payment(booking):
    payment, _ = Payment.objects.get_or_create(
        booking=booking,
        defaults={
            "provider": PaymentProvider.KHALTI,
            "amount": booking.total_amount,
            "status": PaymentStatus.INITIATED,
        },
    )
    if payment.amount != booking.total_amount:
        payment.amount = booking.total_amount
        payment.save(update_fields=["amount", "updated_at"])
    return payment


def log_payment_event(payment, event_type: str, payload: dict | None = None, remarks: str = ""):
    PaymentLog.objects.create(
        payment=payment,
        event_type=event_type,
        payload=payload or {},
        remarks=remarks,
    )


def initiate_khalti_payment(booking, request_obj):
    payment = get_or_create_payment(booking)
    callback_url = settings.KHALTI_CONFIG.get("return_url") or request_obj.build_absolute_uri(reverse("payments:khalti_callback"))
    website_url = settings.KHALTI_CONFIG.get("website_url") or request_obj.build_absolute_uri("/")

    payload = {
        "return_url": callback_url,
        "website_url": website_url,
        "amount": int(Decimal(payment.amount) * 100),
        "purchase_order_id": booking.booking_code,
        "purchase_order_name": f"Metro Bus Booking {booking.booking_code}",
        "customer_info": {
            "name": booking.contact_name,
            "email": booking.contact_email or "",
            "phone": booking.contact_phone,
        },
    }
    response = _post_json(settings.KHALTI_CONFIG["initiate_url"], payload)

    payment.status = PaymentStatus.PENDING
    payment.pidx = response.get("pidx", "")
    payment.payment_reference = response.get("pidx", "")
    payment.raw_response = response
    payment.save(update_fields=["status", "pidx", "payment_reference", "raw_response", "updated_at"])
    log_payment_event(payment, "khalti_initiated", response)
    return payment, response


def verify_khalti_payment(payment: Payment):
    if not payment.pidx:
        raise KhaltiAPIError("Missing Khalti pidx for verification.")

    response = _post_json(settings.KHALTI_CONFIG["lookup_url"], {"pidx": payment.pidx})
    status = (response.get("status") or "").lower()
    expected_amount = int(Decimal(payment.amount) * 100)
    looked_up_amount = int(response.get("total_amount") or 0)
    if looked_up_amount and looked_up_amount != expected_amount:
        raise KhaltiAPIError(
            f"Khalti amount mismatch. Expected {expected_amount} paisa but received {looked_up_amount} paisa."
        )

    with transaction.atomic():
        payment.raw_response = response
        payment.transaction_id = response.get("transaction_id", "") or response.get("txnId", "")
        payment.payment_method = response.get("type", "") or response.get("payment_method", "")
        payment.payment_reference = response.get("pidx", payment.payment_reference)

        if status == "completed":
            payment.status = PaymentStatus.SUCCESS
            payment.paid_at = timezone.now()
            payment.booking.status = BookingStatus.CONFIRMED
            payment.booking.confirmed_at = timezone.now()
            payment.booking.save(update_fields=["status", "confirmed_at", "updated_at"])
            issue_documents_for_booking(payment.booking)
            remarks = "Payment verified successfully."
        elif status in {"pending", "initiated"}:
            payment.status = PaymentStatus.PENDING
            payment.booking.status = BookingStatus.PENDING
            payment.booking.save(update_fields=["status", "updated_at"])
            remarks = "Payment still pending."
        elif status in {"user canceled", "cancelled", "expired", "failed"}:
            payment.status = PaymentStatus.CANCELLED
            payment.booking.status = BookingStatus.FAILED
            payment.booking.save(update_fields=["status", "updated_at"])
            remarks = f"Payment ended with lookup status: {status}."
        elif status in {"refunded", "partially refunded"}:
            payment.status = PaymentStatus.REFUNDED
            payment.booking.status = BookingStatus.FAILED
            payment.booking.save(update_fields=["status", "updated_at"])
            remarks = f"Payment returned refunded status: {status}."
        else:
            payment.status = PaymentStatus.PENDING
            payment.booking.status = BookingStatus.PENDING
            payment.booking.save(update_fields=["status", "updated_at"])
            remarks = f"Payment verification returned unrecognized status: {status or 'unknown'}."

        payment.save(
            update_fields=[
                "raw_response",
                "transaction_id",
                "payment_method",
                "payment_reference",
                "status",
                "paid_at",
                "updated_at",
            ]
        )
        log_payment_event(payment, "khalti_lookup", response, remarks=remarks)

    return payment, response
