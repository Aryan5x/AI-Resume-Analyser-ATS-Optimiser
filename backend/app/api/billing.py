"""Payments (Razorpay / dev simulator) and subscriptions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import Payment, SubscriptionPlan, User
from app.schemas import CreateOrderIn, FailureIn, VerifyIn
from app.services import subscription_service as subs
from app.services.payments import service as pay
from app.services.payments.gateways import DevGateway, get_gateway

router = APIRouter(tags=["billing"])


# ----------------------------------------------------------------- subscriptions
@router.get("/api/subscriptions/plans")
def plans(db: Session = Depends(get_db)):
    rows = db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.price_amount))
    features = subs.plans_config()
    out = [{"code": p.code, "name": p.name, "tier": p.tier, "price_amount": p.price_amount, "currency": p.currency,
            "interval": p.interval, "duration_days": p.duration_days} for p in rows]
    monthly = next((p for p in out if p["code"] == "pro_monthly"), None)
    yearly = next((p for p in out if p["code"] == "pro_yearly"), None)
    savings = round(100 * (1 - yearly["price_amount"] / (12 * monthly["price_amount"]))) if monthly and yearly and monthly["price_amount"] else None
    return {"plans": out, "features": features, "yearly_savings_pct": savings,
            "payment_provider": settings.effective_payment_provider}


@router.get("/api/subscriptions/current")
def current(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {**subs.status_summary(db, user), "entitlements": subs.entitlements(db, user)["features"]}


@router.post("/api/subscriptions/cancel")
def cancel(user: User = Depends(current_user), db: Session = Depends(get_db)):
    subs.cancel(db, user)
    return subs.status_summary(db, user)


# ----------------------------------------------------------------- payments
@router.post("/api/payments/create-order")
def create_order(body: CreateOrderIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return pay.create_order(db, user, body.plan_code)


@router.post("/api/payments/verify")
def verify(body: VerifyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return pay.verify(db, user, body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature)


@router.post("/api/payments/failed")
def failed(body: FailureIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return pay.record_failure(db, user, body.order_id, body.reason or "")


@router.post("/api/payments/dev/simulate")
def dev_simulate(body: FailureIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Development only: plays the role of Razorpay Checkout and returns a signed payment response.
    The browser must still call /api/payments/verify, which checks the HMAC signature server-side."""
    gw = get_gateway()
    if not isinstance(gw, DevGateway):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not available.")
    p = db.scalar(select(Payment).where(Payment.provider_order_id == body.order_id, Payment.user_id == user.id))
    if p is None or p.status != "created":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found or not payable.")
    return gw.simulate_checkout(body.order_id)


@router.post("/api/payments/webhook")
async def webhook(request: Request, db: Session = Depends(get_db),
                  x_razorpay_signature: str = Header(default=""), x_razorpay_event_id: str | None = Header(default=None)):
    body = await request.body()
    return pay.handle_webhook(db, body, x_razorpay_signature, x_razorpay_event_id)


@router.get("/api/payments/history")
def history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()))
    return [{"id": p.id, "receipt_number": p.receipt_number, "plan": p.plan.name, "amount": p.amount, "currency": p.currency,
             "status": p.status, "provider": p.provider, "created_at": p.created_at, "paid_at": p.paid_at,
             "refunded_at": p.refunded_at, "failure_reason": p.failure_reason} for p in rows]


@router.get("/api/payments/{payment_id}/receipt")
def receipt(payment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Payment).where(Payment.id == payment_id, Payment.user_id == user.id))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found.")
    if p.status not in ("paid", "refunded"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Receipts are available for completed payments only.")
    return Response(pay.receipt_pdf(p, user), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{p.receipt_number}.pdf"'})


@router.post("/api/payments/{payment_id}/refund")
def refund(payment_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    return pay.refund(db, payment_id)
