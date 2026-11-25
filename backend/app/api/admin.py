"""Admin panel API. Every route requires an admin account (users.is_admin, or an e-mail listed in ADMIN_EMAILS)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.core.config import settings
from app.database.session import engine, get_db
from app.ml.registry import get_registry
from app.models import User
from app.services import admin_service as svc
from app.services.llm.providers import get_provider
from app.services.payments import service as pay

router = APIRouter(prefix="/api/admin", tags=["admin"])


class BanIn(BaseModel):
    reason: str = Field("", max_length=300)


class GrantIn(BaseModel):
    days: int = Field(..., ge=1, le=3650)
    note: str = Field("", max_length=300)


class ReasonIn(BaseModel):
    reason: str = Field("", max_length=300)


class AdminFlagIn(BaseModel):
    is_admin: bool


@router.get("/me")
def me(admin: User = Depends(admin_user)):
    return {"id": admin.id, "email": admin.email, "full_name": admin.full_name}


@router.get("/overview")
def overview(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.overview(db)


@router.get("/users")
def users(q: str = "", filter: Literal["all", "pro", "free", "banned", "admin"] = "all",
          sort: Literal["newest", "oldest", "email", "last_seen"] = "newest",
          page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
          _: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.list_users(db, q, filter, sort, page, page_size)


@router.get("/users/{user_id}")
def user(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.user_detail(db, user_id)


@router.post("/users/{user_id}/ban")
def ban(user_id: int, body: BanIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.ban(db, admin, user_id, body.reason)


@router.post("/users/{user_id}/unban")
def unban(user_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.unban(db, admin, user_id)


@router.post("/users/{user_id}/grant-pro")
def grant_pro(user_id: int, body: GrantIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.grant_pro(db, admin, user_id, body.days, body.note)


@router.post("/users/{user_id}/revoke-pro")
def revoke_pro(user_id: int, body: ReasonIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.revoke_pro(db, admin, user_id, body.reason)


@router.post("/users/{user_id}/reset-usage")
def reset_usage(user_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.reset_usage(db, admin, user_id)


@router.post("/users/{user_id}/admin")
def set_admin(user_id: int, body: AdminFlagIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.set_admin(db, admin, user_id, body.is_admin)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.delete(db, admin, user_id)


@router.get("/payments")
def payments(status: Literal["all", "created", "paid", "failed", "refunded"] = "all", q: str = "",
             page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
             _: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.list_payments(db, status, q, page, page_size)


@router.post("/payments/{payment_id}/refund")
def refund(payment_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    from app.models import Payment
    p = db.get(Payment, payment_id)
    target = db.get(User, p.user_id) if p else None
    out = pay.refund(db, payment_id)  # validates and commits
    svc.audit(db, admin, "payment.refund", target, payment_id=payment_id, receipt=p.receipt_number if p else None,
              amount=p.amount if p else None, currency=p.currency if p else None)
    db.commit()
    return out


@router.get("/audit")
def audit(action: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
          _: User = Depends(admin_user), db: Session = Depends(get_db)):
    return svc.list_audit(db, action, page, page_size)


@router.get("/system")
def system(_: User = Depends(admin_user)):
    st = get_registry().status()
    return {
        "environment": settings.app_env, "database": engine.dialect.name, "auth_provider": settings.effective_auth_provider,
        "llm": get_provider().info(), "payments": settings.effective_payment_provider,
        "razorpay_live_keys": bool(settings.razorpay_key_id and settings.razorpay_key_id.startswith("rzp_live")),
        "webhook_secret_set": bool(settings.razorpay_webhook_secret),
        "supabase_admin_key_set": bool(settings.supabase_service_role_key),
        "admin_emails_configured": len(settings.admin_list),
        "models_ready": st["ready"], "models": [{"name": a["name"], "loaded": a["loaded"], "error": a["error"]} for a in st["artifacts"]],
    }
