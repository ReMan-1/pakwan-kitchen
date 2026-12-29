"""Payment gateway integrations — real eSewa v2 and Khalti ePayment flows.

Security model:
  * eSewa: request is signed with HMAC-SHA256 (base64) using the merchant
    secret; the redirect-back payload signature is verified before any
    payment is marked PAID. Without valid merchant credentials the method is
    refused — the app never fakes a confirmation.
  * Khalti: payment is initiated server-side with the secret key; the browser
    is redirected to Khalti. On return the pidx is verified against the
    lookup API (amount + status) before marking PAID.
"""
import base64
import hashlib
import hmac
import json
from decimal import Decimal

import requests
from django.conf import settings
from django.urls import reverse

REQUEST_TIMEOUT = 20


class PaymentGatewayError(Exception):
    """Raised for any gateway misconfiguration or verification failure."""


# ---------------------------------------------------------------------------
# eSewa v2 (ePay main v2)
# ---------------------------------------------------------------------------
def esewa_configured() -> bool:
    return bool(settings.ESEWA.get("MERCHANT_CODE") and settings.ESEWA.get("SECRET_KEY"))


def esewa_endpoint() -> str:
    return settings.ESEWA_ENDPOINTS[getattr(settings, "ESEWA_ENV", "test")]


def _hmac_sha256_base64(message: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256)
    return base64.b64encode(digest.digest()).decode("utf-8")


def esewa_initiate(order) -> dict:
    """Build the signed eSewa v2 form (the browser POSTs it automatically)."""
    if not esewa_configured():
        raise PaymentGatewayError(
            "eSewa is not configured on this deployment. Please choose Cash on Delivery."
        )
    total = str(order.total)
    fields = {
        "amount": total,
        "tax_amount": "0",
        "total_amount": total,
        "transaction_uuid": order.number,
        "product_code": settings.ESEWA["MERCHANT_CODE"],
        "product_service_charge": "0",
        "success_url": settings.ESEWA["SUCCESS_URL"],
        "failure_url": settings.ESEWA["FAILURE_URL"],
        "signed_field_names": "total_amount,transaction_uuid,product_code",
    }
    message = "total_amount={total_amount},transaction_uuid={transaction_uuid},product_code={product_code}".format(
        **fields
    )
    fields["signature"] = _hmac_sha256_base64(message, settings.ESEWA["SECRET_KEY"])
    return {"endpoint": esewa_endpoint(), "fields": fields}


def esewa_parse_and_verify(data_b64: str) -> dict:
    """Decode + signature-check the response payload eSewa redirects back with."""
    if not esewa_configured():
        raise PaymentGatewayError("eSewa is not configured on this deployment.")
    try:
        payload = json.loads(base64.b64decode(data_b64).decode("utf-8"))
    except Exception as exc:  # malformed base64/json
        raise PaymentGatewayError("Malformed eSewa response payload.") from exc

    for field in (
        "transaction_code",
        "status",
        "total_amount",
        "transaction_uuid",
        "product_code",
        "signature",
        "signed_field_names",
    ):
        if field not in payload:
            raise PaymentGatewayError("Incomplete eSewa response payload.")

    names = [n for n in payload["signed_field_names"].split(",") if n]
    message = ",".join(f"{name}={payload[name]}" for name in names)
    expected = _hmac_sha256_base64(message, settings.ESEWA["SECRET_KEY"])
    if not hmac.compare_digest(expected, payload["signature"]):
        raise PaymentGatewayError("eSewa signature verification failed — ignoring the response.")
    return payload


def esewa_amount_matches(payload: dict, payment_amount) -> bool:
    try:
        return Decimal(str(payload["total_amount"])) == Decimal(str(payment_amount))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Khalti ePayment v2
# ---------------------------------------------------------------------------
def khalti_configured() -> bool:
    return bool(settings.KHALTI.get("SECRET_KEY"))


def khalti_endpoint() -> str:
    return settings.KHALTI_ENDPOINTS[getattr(settings, "KHALTI_ENV", "test")]


def khalti_headers() -> dict:
    return {
        "Authorization": f"Key {settings.KHALTI['SECRET_KEY']}",
        "Content-Type": "application/json",
    }


def khalti_initiate(order) -> dict:
    """Create a Khalti payment session and return its hosted payment URL."""
    if not khalti_configured():
        raise PaymentGatewayError(
            "Khalti is not configured on this deployment. Please choose Cash on Delivery."
        )
    return_url = f"{settings.KHALTI.get('SITE_URL', '').rstrip('/')}{reverse('orders:khalti_return')}"
    payload = {
        "return_url": return_url,
        "website_url": settings.KHALTI.get("SITE_URL", return_url),
        "amount": str(int(Decimal(order.total) * 100)),  # paisa
        "purchase_order_id": order.number,
        "purchase_order_name": f"Pakwan order {order.number}",
        "customer_info": {
            "name": order.customer_name,
            "email": order.user.email,
            "phone": order.phone,
        },
    }
    try:
        response = requests.post(
            khalti_endpoint(), json=payload, headers=khalti_headers(), timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as exc:
        raise PaymentGatewayError("Could not reach Khalti. Please try again or use COD.") from exc
    if response.status_code != 200:
        detail = response.text[:200]
        raise PaymentGatewayError(f"Khalti rejected the request ({response.status_code}): {detail}")
    data = response.json()
    if not data.get("pidx") or not data.get("payment_url"):
        raise PaymentGatewayError("Khalti response was missing payment details.")
    return data


def khalti_lookup(pidx: str) -> dict:
    """Ask Khalti for the real status of a payment session."""
    try:
        response = requests.post(
            f"{khalti_endpoint().rsplit('/initiate', 1)[0]}lookup/",
            json={"pidx": pidx},
            headers=khalti_headers(),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise PaymentGatewayError("Could not reach Khalti for verification.") from exc
    if response.status_code != 200:
        raise PaymentGatewayError(f"Khalti lookup failed ({response.status_code}).")
    return response.json()
