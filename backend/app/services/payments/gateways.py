"""
Payment gateways.

RazorpayGateway  - real Razorpay Orders API + Checkout.js. Signatures are
                   verified server-side with HMAC-SHA256 (key secret for
                   checkout, webhook secret for webhooks).
DevGateway       - simulated checkout for local development ONLY (refused when
                   APP_ENV=production). It signs with HMAC exactly like
                   Razorpay so the same verification code path runs.
A Stripe gateway can be added by implementing PaymentGateway.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from abc import ABC, abstractmethod

from app.core.config import settings


class PaymentGateway(ABC):
    name = "base"

    @abstractmethod
    def create_order(self, amount: int, currency: str, receipt: str, notes: dict) -> dict: ...

    @abstractmethod
    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str) -> bool: ...

    @abstractmethod
    def verify_webhook(self, body: bytes, signature: str) -> bool: ...

    def fetch_payment(self, payment_id: str) -> dict | None:
        return None

    @abstractmethod
    def refund(self, payment_id: str, amount: int) -> dict: ...

    def public_key(self) -> str | None:
        return None


def _hmac(secret: str, msg: bytes) -> str:
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


class RazorpayGateway(PaymentGateway):
    name = "razorpay"

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str | None):
        import razorpay
        self.client = razorpay.Client(auth=(key_id, key_secret))
        self.key_id, self.key_secret, self.webhook_secret = key_id, key_secret, webhook_secret

    def create_order(self, amount: int, currency: str, receipt: str, notes: dict) -> dict:
        o = self.client.order.create({"amount": amount, "currency": currency, "receipt": receipt, "notes": notes, "payment_capture": 1})
        return {"order_id": o["id"], "amount": o["amount"], "currency": o["currency"]}

    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        expected = _hmac(self.key_secret, f"{order_id}|{payment_id}".encode())
        return hmac.compare_digest(expected, signature or "")

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        if not self.webhook_secret:
            return False
        return hmac.compare_digest(_hmac(self.webhook_secret, body), signature or "")

    def fetch_payment(self, payment_id: str) -> dict | None:
        p = self.client.payment.fetch(payment_id)
        return {"status": p.get("status"), "amount": p.get("amount"), "order_id": p.get("order_id"), "method": p.get("method")}

    def refund(self, payment_id: str, amount: int) -> dict:
        r = self.client.payment.refund(payment_id, {"amount": amount})
        return {"refund_id": r.get("id"), "status": r.get("status")}

    def public_key(self) -> str | None:
        return self.key_id


class DevGateway(PaymentGateway):
    """Development-only simulated gateway. No money moves."""
    name = "dev"

    def __init__(self, secret: str):
        if settings.is_production:
            raise RuntimeError("DevGateway cannot be used in production")
        self.secret = secret

    def create_order(self, amount: int, currency: str, receipt: str, notes: dict) -> dict:
        return {"order_id": f"order_dev_{secrets.token_hex(8)}", "amount": amount, "currency": currency}

    def simulate_checkout(self, order_id: str) -> dict:
        """What Razorpay Checkout would hand the browser after a successful payment."""
        payment_id = f"pay_dev_{secrets.token_hex(8)}"
        return {"razorpay_order_id": order_id, "razorpay_payment_id": payment_id,
                "razorpay_signature": _hmac(self.secret, f"{order_id}|{payment_id}".encode())}

    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        return hmac.compare_digest(_hmac(self.secret, f"{order_id}|{payment_id}".encode()), signature or "")

    def sign_webhook(self, body: bytes) -> str:
        return _hmac(self.secret, body)

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        return hmac.compare_digest(_hmac(self.secret, body), signature or "")

    def fetch_payment(self, payment_id: str) -> dict | None:
        return None

    def refund(self, payment_id: str, amount: int) -> dict:
        return {"refund_id": f"rfnd_dev_{secrets.token_hex(6)}", "status": "processed"}


def get_gateway() -> PaymentGateway:
    p = settings.effective_payment_provider
    if p == "razorpay":
        return RazorpayGateway(settings.razorpay_key_id, settings.razorpay_key_secret, settings.razorpay_webhook_secret)
    if p == "dev":
        return DevGateway(settings.dev_payment_secret)
    raise RuntimeError("No payment gateway is configured (set RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET).")
