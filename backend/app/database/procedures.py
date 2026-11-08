"""
Bridge to the database's stored programs:
  PostgreSQL / Supabase -> PL/pgSQL functions in database/postgres/02_routines.sql
  MySQL                 -> stored procedures in database/mysql/03_routines.sql

When they are installed the backend calls them (sp_dashboard_stats, sp_application_funnel,
sp_score_trend, sp_top_missing_skills, sp_consume_quota, sp_expire_subscriptions) and relies on
their triggers (status-history audit). Otherwise (SQLite in tests, or routines not installed yet)
the same results are computed with equivalent ORM queries, so both paths return identical shapes.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import (Application, Interview, JobDescription, Resume, ResumeAnalysis, ResumeVersion,
                        UserSubscription)

STAGES = ["saved", "applied", "assessment", "interview", "offer", "rejected"]
_AVAILABLE: dict[str, str | None] = {}


def routines(db: Session) -> str | None:
    """'postgresql' / 'mysql' when the stored programs are installed in this database, else None (cached)."""
    bind = db.get_bind()
    key = str(bind.url)
    if key not in _AVAILABLE:
        dialect, found = bind.dialect.name, None
        try:
            if dialect == "postgresql":
                found = db.execute(text("SELECT to_regproc('public.sp_dashboard_stats') IS NOT NULL")).scalar()
            elif dialect == "mysql":
                found = db.execute(text("SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE() "
                                        "AND ROUTINE_NAME = 'sp_dashboard_stats'")).scalar()
        except Exception:  # noqa: BLE001
            found = None
        _AVAILABLE[key] = dialect if found else None
    return _AVAILABLE[key]


def is_mysql(db: Session) -> bool:
    return routines(db) == "mysql"


def is_pg(db: Session) -> bool:
    return routines(db) == "postgresql"


def pg_rows(db: Session, sql: str, **params) -> list[dict]:
    return [{k: _jsonable(v) for k, v in row.items()} for row in db.execute(text(sql), params).mappings().all()]


def _jsonable(v):
    if hasattr(v, "is_integer") or isinstance(v, (int, str)) or v is None:
        return v
    if isinstance(v, datetime):
        return v.isoformat()
    try:
        return float(v)  # Decimal
    except (TypeError, ValueError):
        return str(v)


def call(db: Session, name: str, *args) -> list[list[dict]]:
    """CALL a stored procedure and return every result set as a list of dicts."""
    raw = db.connection().connection.dbapi_connection
    cur = raw.cursor()
    try:
        cur.callproc(name, args)
        sets = []
        while True:
            if cur.description:
                cols = [d[0] for d in cur.description]
                sets.append([{c: _jsonable(v) for c, v in zip(cols, row)} for row in cur.fetchall()])
            if not cur.nextset():
                break
        return sets
    finally:
        cur.close()


def call_out(db: Session, name: str, args: list, n_out: int) -> list:
    """CALL a procedure with trailing OUT parameters (pymysql exposes them as @_<name>_<index>)."""
    raw = db.connection().connection.dbapi_connection
    cur = raw.cursor()
    try:
        cur.callproc(name, args + [None] * n_out)
        while cur.nextset():
            pass
        base = len(args)
        cur.execute("SELECT " + ", ".join(f"@_{name}_{base + i}" for i in range(n_out)))
        return list(cur.fetchone())
    finally:
        cur.close()


# ---------------------------------------------------------------------------- dashboard
def dashboard_stats(db: Session, user_id: int, tier: str) -> dict:
    if is_pg(db):
        return pg_rows(db, "SELECT * FROM sp_dashboard_stats(:u)", u=user_id)[0]
    if is_mysql(db):
        return call(db, "sp_dashboard_stats", user_id)[0][0]
    q = lambda stmt: db.scalar(stmt)  # noqa: E731
    latest = db.scalar(select(ResumeAnalysis.ats_score).where(ResumeAnalysis.user_id == user_id)
                       .order_by(ResumeAnalysis.created_at.desc(), ResumeAnalysis.id.desc()).limit(1))
    avg = q(select(func.avg(ResumeAnalysis.ats_score)).where(ResumeAnalysis.user_id == user_id))
    best = q(select(func.max(ResumeAnalysis.ats_score)).where(ResumeAnalysis.user_id == user_id))
    return {
        "resumes": q(select(func.count()).select_from(Resume).where(Resume.user_id == user_id)),
        "versions": q(select(func.count()).select_from(ResumeVersion).where(ResumeVersion.user_id == user_id)),
        "analyses": q(select(func.count()).select_from(ResumeAnalysis).where(ResumeAnalysis.user_id == user_id)),
        "avg_ats": round(avg, 1) if avg is not None else None, "best_ats": round(best, 1) if best is not None else None,
        "latest_ats": latest,
        "applications": q(select(func.count()).select_from(Application).where(Application.user_id == user_id)),
        "interviews_or_offers": q(select(func.count()).select_from(Application).where(Application.user_id == user_id,
                                                                                    Application.status.in_(["interview", "offer"]))),
        "upcoming_interviews": q(select(func.count()).select_from(Interview).join(Application)
                                 .where(Application.user_id == user_id, Interview.scheduled_at >= datetime.now(timezone.utc))),
        "tier": tier,
    }


def application_funnel(db: Session, user_id: int) -> list[dict]:
    if is_pg(db):
        return pg_rows(db, "SELECT * FROM sp_application_funnel(:u)", u=user_id)
    if is_mysql(db):
        return call(db, "sp_application_funnel", user_id)[0]
    counts = dict(db.execute(select(Application.status, func.count()).where(Application.user_id == user_id)
                             .group_by(Application.status)).all())
    total = sum(counts.values())
    return [{"status": s, "total": counts.get(s, 0), "pct": round(100 * counts.get(s, 0) / total, 1) if total else None} for s in STAGES]


def score_trend(db: Session, user_id: int, limit: int) -> list[dict]:
    if is_pg(db):
        return pg_rows(db, "SELECT * FROM sp_score_trend(:u, :n)", u=user_id, n=limit)
    if is_mysql(db):
        return call(db, "sp_score_trend", user_id, limit)[0]
    rows = db.execute(select(ResumeAnalysis.id, ResumeAnalysis.created_at, ResumeAnalysis.ats_score, ResumeAnalysis.rating,
                             JobDescription.title, JobDescription.company)
                      .join(JobDescription, JobDescription.id == ResumeAnalysis.job_description_id)
                      .where(ResumeAnalysis.user_id == user_id).order_by(ResumeAnalysis.created_at.desc()).limit(limit)).all()
    rows = list(reversed(rows))
    out = []
    for i, r in enumerate(rows):
        window = [x.ats_score for x in rows[max(0, i - 2): i + 1]]
        out.append({"id": r.id, "created_at": r.created_at.isoformat(), "ats_score": round(r.ats_score, 1), "rating": r.rating,
                    "job_title": r.title or "Untitled role", "company": r.company, "moving_avg_3": round(sum(window) / len(window), 1)})
    return out


def top_missing_skills(db: Session, user_id: int, limit: int) -> list[dict]:
    if is_pg(db):
        return pg_rows(db, "SELECT * FROM sp_top_missing_skills(:u, :n)", u=user_id, n=limit)
    if is_mysql(db):
        return call(db, "sp_top_missing_skills", user_id, limit)[0]
    c = Counter()
    for (res,) in db.execute(select(ResumeAnalysis.result).where(ResumeAnalysis.user_id == user_id)):
        c.update(((res or {}).get("skills", {}).get("required", {}) or {}).get("missing", []))
    return [{"skill": s, "times_missing": n} for s, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]


def consume_quota_db(db: Session, user_id: int, feature: str, limit: int | None) -> tuple[bool, int]:
    """Atomic check-and-increment in the database (sp_consume_quota). Caller ensures routines(db) is set."""
    if is_pg(db):
        row = db.execute(text("SELECT allowed, used FROM sp_consume_quota(:u, :f, :l)"), {"u": user_id, "f": feature, "l": limit}).one()
        return bool(row.allowed), int(row.used)
    return consume_quota_mysql(db, user_id, feature, limit)


def consume_quota_mysql(db: Session, user_id: int, feature: str, limit: int | None) -> tuple[bool, int]:
    allowed, used = call_out(db, "sp_consume_quota", [user_id, feature, limit], 2)
    return bool(allowed), int(used or 0)


def expire_subscriptions(db: Session) -> int:
    if is_pg(db):
        n = db.execute(text("SELECT sp_expire_subscriptions()")).scalar()
        db.commit()
        return int(n or 0)
    if is_mysql(db):
        (n,) = call_out(db, "sp_expire_subscriptions", [], 1)
        db.commit()
        return int(n or 0)
    now = datetime.now(timezone.utc)
    n = 0
    for s in db.scalars(select(UserSubscription).where(UserSubscription.status.in_(["pro_active", "cancelled"]))):
        end = s.current_period_end if s.current_period_end.tzinfo else s.current_period_end.replace(tzinfo=timezone.utc)
        if end <= now:
            s.status, n = "pro_expired", n + 1
    db.commit()
    return n
