"""
Admin panel logic: platform overview, user management (ban, free Pro, usage reset, admin role, deletion),
payments and the audit log. Every change is written to admin_audit_log.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.supabase_auth import get_verifier
from app.models import (AdminAuditLog, Application, CareerReport, FeatureUsage, JobDescription, Payment, Resume,
                        ResumeAnalysis, ResumeVersion, SubscriptionEvent, SubscriptionPlan, User, UserSubscription)
from app.services import account_service
from app.services import subscription_service as subs

ACTIVE = ("pro_active", "cancelled")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def audit(db: Session, admin: User, action: str, target: User | None = None, **details) -> None:
    db.add(AdminAuditLog(admin_id=admin.id, admin_email=admin.email, action=action,
                         target_user_id=target.id if target else None, target_email=target.email if target else None,
                         details=details))


def _pro_now():
    """SQL condition: the user has Pro right now."""
    return exists().where(UserSubscription.user_id == User.id, UserSubscription.status.in_(ACTIVE),
                          UserSubscription.current_period_end > _now())


def _page(q, db: Session, page: int, page_size: int):
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    rows = db.execute(q.offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total


# ----------------------------------------------------------------------------------------------- overview
def overview(db: Session) -> dict:
    now = _now()
    d7, d30 = now - timedelta(days=7), now - timedelta(days=30)
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    signups = Counter()
    for (created,) in db.execute(select(User.created_at).where(User.created_at >= d30)):
        signups[_aware(created).date().isoformat()] += 1
    days = [(now - timedelta(days=i)).date().isoformat() for i in range(29, -1, -1)]

    revenue = {cur: amt for cur, amt in db.execute(
        select(Payment.currency, func.sum(Payment.amount)).where(Payment.status == "paid").group_by(Payment.currency))}
    revenue_30d = {cur: amt for cur, amt in db.execute(
        select(Payment.currency, func.sum(Payment.amount)).where(Payment.status == "paid", Payment.paid_at >= d30)
        .group_by(Payment.currency))}
    recent_payments = [_payment_row(p, e) for p, e in db.execute(
        select(Payment, User.email).join(User, User.id == Payment.user_id).order_by(Payment.created_at.desc()).limit(6))]
    return {
        "users": {"total": count(User), "new_7d": count(User, User.created_at >= d7), "new_30d": count(User, User.created_at >= d30),
                  "active_7d": count(User, User.last_seen_at >= d7), "pro": db.scalar(select(func.count()).select_from(User).where(_pro_now())) or 0,
                  "banned": count(User, User.banned_at.is_not(None)), "admins": count(User, User.is_admin.is_(True))},
        "content": {"resumes": count(Resume), "analyses": count(ResumeAnalysis), "analyses_7d": count(ResumeAnalysis, ResumeAnalysis.created_at >= d7),
                    "applications": count(Application), "career_reports": count(CareerReport)},
        "payments": {"paid": count(Payment, Payment.status == "paid"), "failed_30d": count(Payment, Payment.status == "failed", Payment.created_at >= d30),
                     "refunded": count(Payment, Payment.status == "refunded"), "revenue": revenue, "revenue_30d": revenue_30d,
                     "provider": settings.effective_payment_provider},
        "signups_30d": [{"date": d, "count": signups.get(d, 0)} for d in days],
        "recent_payments": recent_payments,
    }


# ----------------------------------------------------------------------------------------------- users
def _user_row(db: Session, u: User, resumes: int, analyses: int) -> dict:
    summary = subs.status_summary(db, u)
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "created_at": _aware(u.created_at),
            "last_seen_at": _aware(u.last_seen_at), "is_admin": u.is_admin, "banned": u.banned_at is not None,
            "auth": "supabase" if u.supabase_id else "local", "tier": summary["tier"], "plan": summary["plan"],
            "pro_until": summary["current_period_end"] if summary["tier"] == "pro" else None,
            "resumes": resumes, "analyses": analyses}


def list_users(db: Session, q: str = "", filter_: str = "all", sort: str = "newest", page: int = 1, page_size: int = 25) -> dict:
    resumes = select(func.count()).select_from(Resume).where(Resume.user_id == User.id).correlate(User).scalar_subquery()
    analyses = select(func.count()).select_from(ResumeAnalysis).where(ResumeAnalysis.user_id == User.id).correlate(User).scalar_subquery()
    stmt = select(User, resumes.label("resumes"), analyses.label("analyses"))
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like)))
    stmt = stmt.where({
        "pro": _pro_now(), "free": ~_pro_now(), "banned": User.banned_at.is_not(None), "admin": User.is_admin.is_(True),
    }.get(filter_, User.id.is_not(None)))
    order = {"newest": User.created_at.desc(), "oldest": User.created_at.asc(), "email": User.email.asc(),
             "last_seen": User.last_seen_at.desc()}.get(sort, User.created_at.desc())
    rows, total = _page(stmt.order_by(order, User.id.desc()), db, page, page_size)
    return {"items": [_user_row(db, u, r, a) for u, r, a in rows], "total": total, "page": page, "page_size": page_size}


def get_user(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return u


def user_detail(db: Session, user_id: int) -> dict:
    u = get_user(db, user_id)
    count = lambda model: db.scalar(select(func.count()).select_from(model).where(model.user_id == u.id)) or 0
    period = _now().strftime("%Y-%m")
    usage = {f.feature: f.count for f in db.scalars(select(FeatureUsage).where(FeatureUsage.user_id == u.id, FeatureUsage.period == period))}
    analyses = [{"id": a.id, "ats_score": a.ats_score, "rating": a.rating, "created_at": _aware(a.created_at),
                 "job_title": jd.title if jd else None, "company": jd.company if jd else None}
                for a, jd in db.execute(select(ResumeAnalysis, JobDescription).outerjoin(JobDescription, JobDescription.id == ResumeAnalysis.job_description_id)
                                        .where(ResumeAnalysis.user_id == u.id).order_by(ResumeAnalysis.created_at.desc()).limit(10))]
    subscriptions = [{"id": s.id, "plan": s.plan.code, "status": s.status, "start": _aware(s.current_period_start),
                      "end": _aware(s.current_period_end), "created_at": _aware(s.created_at)}
                     for s in db.scalars(select(UserSubscription).where(UserSubscription.user_id == u.id).order_by(UserSubscription.id.desc()))]
    payments = [_payment_row(p, u.email) for p in db.scalars(select(Payment).where(Payment.user_id == u.id).order_by(Payment.created_at.desc()))]
    events = [{"type": e.event_type, "payload": e.payload, "created_at": _aware(e.created_at)}
              for e in db.scalars(select(SubscriptionEvent).where(SubscriptionEvent.user_id == u.id).order_by(SubscriptionEvent.created_at.desc()).limit(15))]
    history = [_audit_row(a) for a in db.scalars(select(AdminAuditLog).where(AdminAuditLog.target_user_id == u.id)
                                                .order_by(AdminAuditLog.created_at.desc()).limit(20))]
    return {
        "user": {**_user_row(db, u, count(Resume), count(ResumeAnalysis)), "email_verified": u.email_verified,
                 "target_role": u.target_role, "target_company": u.target_company, "experience_level": u.experience_level,
                 "banned_at": _aware(u.banned_at), "ban_reason": u.ban_reason, "supabase_id": u.supabase_id},
        "subscription": subs.status_summary(db, u),
        "counts": {"resumes": count(Resume), "versions": count(ResumeVersion), "analyses": count(ResumeAnalysis),
                   "applications": count(Application), "career_reports": count(CareerReport)},
        "usage_this_month": usage, "limits": subs.entitlements(db, u)["features"],
        "recent_analyses": analyses, "subscriptions": subscriptions, "payments": payments,
        "subscription_events": events, "admin_history": history,
    }


def _not_self(admin: User, target: User, what: str) -> None:
    if admin.id == target.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"You can't {what} your own account.")


def _sync_supabase_ban(target: User, banned: bool) -> bool:
    v = get_verifier()
    return bool(target.supabase_id and v and v.set_banned(target.supabase_id, banned))


def ban(db: Session, admin: User, user_id: int, reason: str) -> dict:
    u = get_user(db, user_id)
    _not_self(admin, u, "ban")
    if u.is_admin:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Remove admin access before banning this account.")
    u.banned_at, u.ban_reason = _now(), (reason or "").strip()[:300] or None
    synced = _sync_supabase_ban(u, True)
    audit(db, admin, "user.ban", u, reason=u.ban_reason, supabase_synced=synced)
    db.commit()
    return {"banned": True, "supabase_synced": synced}


def unban(db: Session, admin: User, user_id: int) -> dict:
    u = get_user(db, user_id)
    u.banned_at, u.ban_reason = None, None
    synced = _sync_supabase_ban(u, False)
    audit(db, admin, "user.unban", u, supabase_synced=synced)
    db.commit()
    return {"banned": False, "supabase_synced": synced}


def grant_pro(db: Session, admin: User, user_id: int, days: int, note: str = "") -> dict:
    u = get_user(db, user_id)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.tier == "pro", SubscriptionPlan.is_active.is_(True))
                     .order_by(SubscriptionPlan.duration_days.asc()))  # the monthly plan; the length comes from `days`
    if plan is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "No Pro plan is configured.")
    sub = subs.activate_pro(db, u, plan, source_ref=f"admin:{admin.email}", days=days, event_type="subscription.granted")
    audit(db, admin, "subscription.grant", u, days=days, note=note.strip()[:300], until=sub.current_period_end.isoformat())
    db.commit()
    return subs.status_summary(db, u)


def revoke_pro(db: Session, admin: User, user_id: int, reason: str = "") -> dict:
    u = get_user(db, user_id)
    subs.revoke_pro(db, u.id, reason=f"admin {admin.email}: {reason}".strip(": "))
    audit(db, admin, "subscription.revoke", u, reason=reason.strip()[:300])
    db.commit()
    return subs.status_summary(db, u)


def reset_usage(db: Session, admin: User, user_id: int) -> dict:
    u = get_user(db, user_id)
    period = _now().strftime("%Y-%m")
    rows = list(db.scalars(select(FeatureUsage).where(FeatureUsage.user_id == u.id, FeatureUsage.period == period)))
    for r in rows:
        db.delete(r)
    audit(db, admin, "usage.reset", u, period=period, features=[r.feature for r in rows])
    db.commit()
    return {"reset": len(rows)}


def set_admin(db: Session, admin: User, user_id: int, value: bool) -> dict:
    u = get_user(db, user_id)
    if not value:
        _not_self(admin, u, "remove admin access from")
        if u.email.lower() in settings.admin_list:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "This e-mail is listed in ADMIN_EMAILS on the server; remove it there first.")
    if value and u.banned_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unban this account before making it an admin.")
    u.is_admin = value
    audit(db, admin, "user.admin_grant" if value else "user.admin_revoke", u)
    db.commit()
    return {"is_admin": u.is_admin}


def delete(db: Session, admin: User, user_id: int) -> dict:
    u = get_user(db, user_id)
    _not_self(admin, u, "delete")
    audit(db, admin, "user.delete", u, full_name=u.full_name)
    db.flush()
    removed_auth = account_service.delete_user(db, u)  # commits
    return {"deleted": True, "supabase_auth_removed": removed_auth}


# ----------------------------------------------------------------------------------------------- payments & audit
def _payment_row(p: Payment, email: str | None) -> dict:
    return {"id": p.id, "user_id": p.user_id, "email": email, "plan": p.plan.code if p.plan else None, "provider": p.provider,
            "amount": p.amount, "currency": p.currency, "status": p.status, "receipt_number": p.receipt_number,
            "provider_payment_id": p.provider_payment_id, "failure_reason": p.failure_reason,
            "created_at": _aware(p.created_at), "paid_at": _aware(p.paid_at), "refunded_at": _aware(p.refunded_at)}


def list_payments(db: Session, status_: str = "all", q: str = "", page: int = 1, page_size: int = 25) -> dict:
    stmt = select(Payment, User.email).join(User, User.id == Payment.user_id)
    if status_ in ("created", "paid", "failed", "refunded"):
        stmt = stmt.where(Payment.status == status_)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(Payment.receipt_number).like(like)))
    rows, total = _page(stmt.order_by(Payment.created_at.desc()), db, page, page_size)
    return {"items": [_payment_row(p, e) for p, e in rows], "total": total, "page": page, "page_size": page_size}


def _audit_row(a: AdminAuditLog) -> dict:
    return {"id": a.id, "admin_email": a.admin_email, "action": a.action, "target_user_id": a.target_user_id,
            "target_email": a.target_email, "details": a.details, "created_at": _aware(a.created_at)}


def list_audit(db: Session, action: str = "", page: int = 1, page_size: int = 50) -> dict:
    stmt = select(AdminAuditLog)
    if action:
        stmt = stmt.where(AdminAuditLog.action.like(f"{action}%"))
    rows, total = _page(stmt.order_by(AdminAuditLog.created_at.desc()), db, page, page_size)
    return {"items": [_audit_row(a) for (a,) in rows], "total": total, "page": page, "page_size": page_size}
