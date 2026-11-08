"""
Payment workflow:
  1. create_order   -> Payment(created) + UserSubscription(payment_pending)
  2. browser runs Razorpay Checkout (or the dev simulator)
  3. verify         -> HMAC signature check (+ Razorpay payment fetch: status & amount)
                       -> Payment(paid) -> Pro activated. Idempotent.
  4. webhook        -> signature check, idempotency by event id, handles
                       payment.captured / order.paid / payment.failed / refund.processed
Pro is never granted from a frontend "success" message alone.
"""
from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Payment, PaymentTransaction, SubscriptionEvent, SubscriptionPlan, User, UserSubscription
from app.services import subscription_service as subs
from app.services.payments.gateways import get_gateway

SAFE_FIELDS = {"id", "entity", "amount", "currency", "status", "order_id", "method", "captured", "error_code",
               "error_description", "error_reason", "refund_status", "amount_refunded", "created_at", "payment_id"}


def _sanitize(entity: dict) -> dict:
    """Never persist card/bank/contact details from gateway payloads."""
    return {k: v for k, v in (entity or {}).items() if k in SAFE_FIELDS}


def _txn(db: Session, payment: Payment, type_: str, status_: str, ref: str | None = None, details: dict | None = None):
    db.add(PaymentTransaction(payment_id=payment.id, type=type_, status=status_, provider_ref=ref,
                              amount=payment.amount, details=details or {}))


def create_order(db: Session, user: User, plan_code: str) -> dict:
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code, SubscriptionPlan.is_active.is_(True)))
    if plan is None or plan.tier != "pro":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown plan.")
    try:
        gw = get_gateway()
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    receipt = f"RCPT-{datetime.now(timezone.utc):%Y%m%d}-{user.id}-{hashlib.sha1(str(datetime.now().timestamp()).encode()).hexdigest()[:6].upper()}"
    order = gw.create_order(plan.price_amount, plan.currency, receipt, {"user_id": str(user.id), "plan": plan.code})
    pay = Payment(user_id=user.id, plan_id=plan.id, provider=gw.name, provider_order_id=order["order_id"],
                  amount=plan.price_amount, currency=plan.currency, status="created", receipt_number=receipt)
    db.add(pay)
    for p in db.scalars(select(UserSubscription).where(UserSubscription.user_id == user.id, UserSubscription.status == "payment_pending")):
        db.delete(p)
    db.add(UserSubscription(user_id=user.id, plan_id=plan.id, status="payment_pending"))
    db.flush()
    _txn(db, pay, "order_created", "created", order["order_id"])
    db.commit()
    return {"order_id": order["order_id"], "amount": order["amount"], "currency": order["currency"], "provider": gw.name,
            "key_id": gw.public_key(), "plan": {"code": plan.code, "name": plan.name, "duration_days": plan.duration_days},
            "receipt": receipt, "prefill": {"name": user.full_name, "email": user.email},
            "test_mode": gw.name == "dev" or (gw.public_key() or "").startswith("rzp_test")}


def verify(db: Session, user: User, order_id: str, payment_id: str, signature: str) -> dict:
    pay = db.scalar(select(Payment).where(Payment.provider_order_id == order_id, Payment.user_id == user.id))
    if pay is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found.")
    if pay.status == "paid":  # idempotent (double-click, retry, webhook already processed)
        return {"status": "paid", "already_processed": True, "subscription": subs.status_summary(db, user)}
    gw = get_gateway()
    if gw.name != pay.provider:
        raise HTTPException(status.HTTP_409_CONFLICT, "Order was created with a different payment provider.")
    if not gw.verify_payment_signature(order_id, payment_id, signature):
        pay.status, pay.failure_reason = "failed", "signature verification failed"
        _txn(db, pay, "verify_failed", "invalid_signature", payment_id)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment verification failed. You have not been charged for Pro access.")
    remote = gw.fetch_payment(payment_id)
    if remote is not None:
        if remote.get("order_id") != order_id or int(remote.get("amount") or 0) != pay.amount or remote.get("status") not in ("captured", "authorized"):
            pay.status, pay.failure_reason = "failed", f"gateway status {remote.get('status')}"
            _txn(db, pay, "verify_failed", "gateway_mismatch", payment_id, _sanitize(remote))
            db.commit()
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The payment gateway did not confirm this payment.")
    _mark_paid(db, pay, payment_id, "verify_success")
    db.commit()
    return {"status": "paid", "already_processed": False, "subscription": subs.status_summary(db, user)}


def _mark_paid(db: Session, pay: Payment, payment_id: str, txn_type: str) -> None:
    pay.status, pay.provider_payment_id, pay.paid_at = "paid", payment_id, datetime.now(timezone.utc)
    user = db.get(User, pay.user_id)
    sub = subs.activate_pro(db, user, pay.plan, source_ref=payment_id)
    pay.subscription_id = sub.id
    _txn(db, pay, txn_type, "paid", payment_id)


def record_failure(db: Session, user: User, order_id: str, reason: str) -> dict:
    pay = db.scalar(select(Payment).where(Payment.provider_order_id == order_id, Payment.user_id == user.id))
    if pay is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found.")
    if pay.status == "created":
        pay.status, pay.failure_reason = "failed", (reason or "checkout failed")[:300]
        _txn(db, pay, "checkout_failed", "failed", None, {"reason": (reason or "")[:300]})
        for p in db.scalars(select(UserSubscription).where(UserSubscription.user_id == user.id, UserSubscription.status == "payment_pending")):
            db.delete(p)
        db.commit()
    return {"status": pay.status}


def handle_webhook(db: Session, body: bytes, signature: str, event_id: str | None) -> dict:
    gw = get_gateway()
    if not gw.verify_webhook(body, signature):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid webhook signature.")
    payload = json.loads(body)
    key = event_id or hashlib.sha256(body).hexdigest()
    event = payload.get("event", "unknown")
    try:
        ev = SubscriptionEvent(event_type=f"webhook.{event}", provider_event_id=key,
                               payload={"event": event, "entities": list((payload.get("payload") or {}).keys())})
        db.add(ev)
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate", "event": event}

    ent = payload.get("payload", {})
    p_ent = (ent.get("payment") or {}).get("entity") or {}
    order_id = p_ent.get("order_id") or ((ent.get("order") or {}).get("entity") or {}).get("id")
    pay = db.scalar(select(Payment).where(Payment.provider_order_id == order_id)) if order_id else None
    if pay is None and event.startswith("refund"):
        pid = ((ent.get("refund") or {}).get("entity") or {}).get("payment_id")
        pay = db.scalar(select(Payment).where(Payment.provider_payment_id == pid)) if pid else None
    result = "ignored"
    if pay is not None:
        ev.user_id = pay.user_id
        if event in ("payment.captured", "order.paid") and pay.status != "paid":
            if int(p_ent.get("amount") or pay.amount) == pay.amount:
                _mark_paid(db, pay, p_ent.get("id") or pay.provider_payment_id or "", "webhook")
                result = "activated"
        elif event == "payment.failed" and pay.status == "created":
            pay.status, pay.failure_reason = "failed", (p_ent.get("error_description") or "payment failed")[:300]
            _txn(db, pay, "webhook", "failed", p_ent.get("id"), _sanitize(p_ent))
            result = "marked_failed"
        elif event == "refund.processed" and pay.status == "paid":
            _apply_refund(db, pay, ((ent.get("refund") or {}).get("entity") or {}).get("id"))
            result = "refunded"
        else:
            _txn(db, pay, "webhook", event, p_ent.get("id"), _sanitize(p_ent))
            result = "recorded"
    db.commit()
    return {"status": "ok", "event": event, "result": result}


def _apply_refund(db: Session, pay: Payment, refund_ref: str | None) -> None:
    pay.status, pay.refunded_at = "refunded", datetime.now(timezone.utc)
    _txn(db, pay, "refund", "processed", refund_ref)
    subs.revoke_pro(db, pay.user_id, reason=f"refund of {pay.receipt_number}")


def refund(db: Session, payment_id: int) -> dict:
    pay = db.get(Payment, payment_id)
    if pay is None or pay.status != "paid":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only paid payments can be refunded.")
    r = get_gateway().refund(pay.provider_payment_id, pay.amount)
    _apply_refund(db, pay, r.get("refund_id"))
    db.commit()
    return {"status": "refunded", "refund": r}


def receipt_pdf(pay: Payment, user: User) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18)
    c.drawString(20 * mm, h - 25 * mm, settings.app_name)
    c.setFont("Helvetica", 11)
    c.drawString(20 * mm, h - 33 * mm, "Payment receipt" + (" (TEST MODE - no real payment)" if pay.provider == "dev" else ""))
    rows = [("Receipt number", pay.receipt_number), ("Billed to", f"{user.full_name or ''} <{user.email}>"),
            ("Plan", pay.plan.name), ("Amount", f"{pay.currency} {pay.amount / 100:,.2f}"), ("Status", pay.status.upper()),
            ("Order ID", pay.provider_order_id), ("Payment ID", pay.provider_payment_id or "-"),
            ("Paid on", pay.paid_at.strftime("%d %b %Y %H:%M UTC") if pay.paid_at else "-"), ("Gateway", pay.provider)]
    y = h - 50 * mm
    for k, v in rows:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(20 * mm, y, k)
        c.setFont("Helvetica", 10)
        c.drawString(70 * mm, y, str(v))
        y -= 8 * mm
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(20 * mm, 20 * mm, "This receipt was generated electronically. Card details are never stored by this application.")
    c.showPage()
    c.save()
    return buf.getvalue()
