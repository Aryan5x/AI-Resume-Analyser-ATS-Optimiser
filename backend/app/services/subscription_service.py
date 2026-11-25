"""
Subscriptions and entitlements.

The effective tier is always computed server-side from user_subscriptions:
  pro  <=> a subscription with status pro_active or cancelled (cancel at period
           end) whose current_period_end is in the future.
Expired subscriptions are flipped to pro_expired lazily on read.
Feature access and quotas come from core/plans.json (centrally configurable).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import FeatureUsage, SubscriptionEvent, SubscriptionPlan, User, UserSubscription


@lru_cache(maxsize=1)
def plans_config() -> dict:
    return json.loads(settings.plans_config.read_text(encoding="utf-8"))["features"]


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def seed_plans(db: Session) -> None:
    """Create/refresh plans from configuration (prices come from env, never hardcoded in code paths)."""
    wanted = [
        ("free", "Free", "free", 0, None, None),
        ("pro_monthly", "Pro Monthly", "pro", settings.pro_monthly_price, "month", settings.pro_monthly_days),
        ("pro_yearly", "Pro Yearly", "pro", settings.pro_yearly_price, "year", settings.pro_yearly_days),
    ]
    for code, name, tier, price, interval, days in wanted:
        p = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        if p is None:
            p = SubscriptionPlan(code=code)
            db.add(p)
        p.name, p.tier, p.price_amount, p.currency, p.interval, p.duration_days, p.is_active = \
            name, tier, price, settings.currency, interval, days, True
    db.commit()


def current_subscription(db: Session, user: User) -> UserSubscription | None:
    sub = db.scalar(select(UserSubscription).where(UserSubscription.user_id == user.id,
                                                   UserSubscription.status.in_(["pro_active", "cancelled", "pro_expired"]))
                    .order_by(UserSubscription.current_period_end.is_(None), UserSubscription.current_period_end.desc(),
                              UserSubscription.id.desc()))  # portable "NULLS LAST" (MySQL has no NULLS LAST)
    if sub and sub.status in ("pro_active", "cancelled"):
        end = _aware(sub.current_period_end)
        if end and end <= datetime.now(timezone.utc):
            sub.status = "pro_expired"
            db.add(SubscriptionEvent(user_id=user.id, subscription_id=sub.id, event_type="subscription.expired", payload={}))
            db.commit()
    return sub


def tier(db: Session, user: User) -> str:
    sub = current_subscription(db, user)
    if sub and sub.status in ("pro_active", "cancelled") and _aware(sub.current_period_end) > datetime.now(timezone.utc):
        return "pro"
    return "free"


def status_summary(db: Session, user: User) -> dict:
    sub = current_subscription(db, user)
    t = tier(db, user)
    pending = db.scalar(select(UserSubscription).where(UserSubscription.user_id == user.id,
                                                       UserSubscription.status == "payment_pending"))
    if t == "pro":
        st = "cancelled" if sub.status == "cancelled" else "pro_active"
    elif pending:
        st = "payment_pending"
    elif sub and sub.status == "pro_expired":
        st = "pro_expired"
    else:
        st = "free"
    return {
        "tier": t, "status": st,
        "plan": sub.plan.code if (sub and t == "pro") else "free",
        "plan_name": sub.plan.name if (sub and t == "pro") else "Free",
        "current_period_start": _aware(sub.current_period_start) if sub else None,
        "current_period_end": _aware(sub.current_period_end) if sub else None,
        "cancel_at_period_end": bool(sub and sub.cancel_at_period_end and t == "pro"),
    }


def activate_pro(db: Session, user: User, plan: SubscriptionPlan, source_ref: str, days: int | None = None,
                 event_type: str = "subscription.activated") -> UserSubscription:
    """Extend (or start) Pro. Buying again while active stacks the new period on top of the current end.
    `days` overrides the plan length (free Pro granted from the admin panel)."""
    now = datetime.now(timezone.utc)
    sub = current_subscription(db, user)
    start = now
    if sub and sub.status in ("pro_active", "cancelled") and _aware(sub.current_period_end) > now:
        start = _aware(sub.current_period_end)
    new = UserSubscription(user_id=user.id, plan_id=plan.id, status="pro_active", current_period_start=now,
                           current_period_end=start + timedelta(days=days or plan.duration_days or 30))
    if sub and sub.status in ("pro_active", "cancelled") and _aware(sub.current_period_end) > now:
        sub.status = "pro_expired"  # superseded by the extended subscription
        new.current_period_start = _aware(sub.current_period_start) or now
    for p in db.scalars(select(UserSubscription).where(UserSubscription.user_id == user.id,
                                                       UserSubscription.status == "payment_pending")):
        db.delete(p)
    db.add(new)
    db.flush()
    db.add(SubscriptionEvent(user_id=user.id, subscription_id=new.id, event_type=event_type,
                             payload={"plan": plan.code, "ref": source_ref, "period_end": new.current_period_end.isoformat()}))
    return new


def cancel(db: Session, user: User) -> UserSubscription:
    sub = current_subscription(db, user)
    if not sub or tier(db, user) != "pro":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You do not have an active Pro subscription.")
    if sub.status == "cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "Subscription is already cancelled.")
    sub.status = "cancelled"
    sub.cancel_at_period_end = True
    sub.cancelled_at = datetime.now(timezone.utc)
    db.add(SubscriptionEvent(user_id=user.id, subscription_id=sub.id, event_type="subscription.cancelled",
                             payload={"access_until": _aware(sub.current_period_end).isoformat()}))
    db.commit()
    return sub


def revoke_pro(db: Session, user_id: int, reason: str) -> None:
    """Immediate revocation (e.g. refund processed)."""
    now = datetime.now(timezone.utc)
    for sub in db.scalars(select(UserSubscription).where(UserSubscription.user_id == user_id,
                                                         UserSubscription.status.in_(["pro_active", "cancelled"]))):
        sub.status = "pro_expired"
        sub.current_period_end = now
        db.add(SubscriptionEvent(user_id=user_id, subscription_id=sub.id, event_type="subscription.revoked", payload={"reason": reason}))


# --------------------------------------------------------------------------- entitlements
def _period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def limit_for(db: Session, user: User, feature: str):
    cfg = plans_config().get(feature)
    if cfg is None:
        raise KeyError(f"Unknown feature '{feature}'")
    return cfg[tier(db, user)]


def has_feature(db: Session, user: User, feature: str) -> bool:
    v = limit_for(db, user, feature)
    return v is None or (v is not False and v != 0)


def usage(db: Session, user: User, feature: str) -> int:
    row = db.scalar(select(FeatureUsage).where(FeatureUsage.user_id == user.id, FeatureUsage.feature == feature,
                                               FeatureUsage.period == _period()))
    return row.count if row else 0


def require_feature(db: Session, user: User, feature: str) -> None:
    if not has_feature(db, user, feature):
        label = plans_config()[feature]["label"]
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            detail={"code": "pro_required", "feature": feature,
                                    "message": f"{label} is a Pro feature. Upgrade to Pro to unlock it."})


def consume_quota(db: Session, user: User, feature: str) -> None:
    """Check and increment a monthly quota. Raises 402 when exhausted."""
    lim = limit_for(db, user, feature)
    from app.database.procedures import consume_quota_db, routines
    if routines(db) and lim is not False:  # sp_consume_quota (PL/pgSQL or MySQL) does check+increment atomically
        allowed, _ = consume_quota_db(db, user.id, feature, None if lim in (None, True) else int(lim))
        if not allowed:
            label = plans_config()[feature]["label"]
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                                detail={"code": "quota_exceeded", "feature": feature, "limit": lim,
                                        "message": f"You have used all {lim} {label.lower()} on the Free plan this month. Upgrade to Pro for unlimited use."})
        return
    if lim is None or lim is True:
        _inc(db, user, feature)
        return
    if lim is False or usage(db, user, feature) >= int(lim):
        label = plans_config()[feature]["label"]
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            detail={"code": "quota_exceeded", "feature": feature, "limit": lim,
                                    "message": f"You have used all {lim} {label.lower()} on the Free plan this month. Upgrade to Pro for unlimited use."})
    _inc(db, user, feature)


def check_cap(db: Session, user: User, feature: str, current_count: int) -> None:
    lim = limit_for(db, user, feature)
    if lim is not None and lim is not True and current_count >= int(lim):
        label = plans_config()[feature]["label"]
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            detail={"code": "limit_reached", "feature": feature, "limit": lim,
                                    "message": f"The Free plan allows {lim} {label.lower()}. Upgrade to Pro for unlimited."})


def _inc(db: Session, user: User, feature: str) -> None:
    row = db.scalar(select(FeatureUsage).where(FeatureUsage.user_id == user.id, FeatureUsage.feature == feature,
                                               FeatureUsage.period == _period()))
    if row is None:
        row = FeatureUsage(user_id=user.id, feature=feature, period=_period(), count=0)
        db.add(row)
    row.count += 1
    db.flush()


def entitlements(db: Session, user: User) -> dict:
    t = tier(db, user)
    out = {}
    for key, cfg in plans_config().items():
        v = cfg[t]
        item = {"label": cfg["label"], "free": cfg["free"], "pro": cfg["pro"], "value": v,
                "enabled": v is None or (v is not False and v != 0)}
        if cfg.get("kind") == "quota":
            item["used_this_month"] = usage(db, user, key)
        out[key] = item
    return {"tier": t, "features": out}
