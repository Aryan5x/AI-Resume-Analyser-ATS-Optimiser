"""
MySQL stored programs (functions, procedures, triggers, views).

Runs against the MySQL database configured in .env (DATABASE_URL=mysql+pymysql://...) or MYSQL_TEST_URL.
Everything happens inside one transaction that is rolled back, so no data is left behind.
Skipped automatically when no MySQL server is reachable.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest
from conftest import ROOT
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


def _mysql_url() -> str | None:
    if os.getenv("MYSQL_TEST_URL"):
        return os.environ["MYSQL_TEST_URL"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL=") and "mysql" in line:
                return line.split("=", 1)[1].strip()
    return None


@pytest.fixture(scope="module")
def conn():
    url = _mysql_url()
    if not url:
        pytest.skip("No MySQL URL configured")
    try:
        eng = create_engine(url)
        c = eng.connect()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MySQL not reachable: {exc.__class__.__name__}")
    if not c.execute(text("SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE()")).scalar():
        c.close()
        pytest.skip("Stored programs not installed (run database/03_routines.sql)")
    tx = c.begin()
    yield c
    tx.rollback()
    c.close()


@pytest.fixture(scope="module")
def ids(conn):
    now = datetime.utcnow()
    conn.execute(text("INSERT INTO users (email, password_hash, full_name, is_active, is_admin, created_at, updated_at) "
                      "VALUES ('routine-test@example.com', 'x', 'Routine Test', 1, 0, :n, :n)"), {"n": now})
    uid = conn.execute(text("SELECT id FROM users WHERE email='routine-test@example.com'")).scalar()
    plan = conn.execute(text("SELECT id FROM subscription_plans WHERE code='pro_monthly'")).scalar()
    if plan is None:
        conn.execute(text("INSERT INTO subscription_plans (code, name, tier, price_amount, currency, `interval`, duration_days, is_active) "
                          "VALUES ('pro_monthly','Pro Monthly','pro',29900,'INR','month',30,1)"))
        plan = conn.execute(text("SELECT id FROM subscription_plans WHERE code='pro_monthly'")).scalar()
    return {"uid": uid, "plan": plan, "now": now}


def test_functions(conn, ids):
    assert conn.execute(text("SELECT fn_ats_rating(83), fn_ats_rating(66), fn_ats_rating(55), fn_ats_rating(10)")).one() == \
        ("Excellent", "Good", "Fair", "Needs work")
    assert conn.execute(text("SELECT fn_money(249900, 'INR')")).scalar() == "INR 2,499.00"
    assert conn.execute(text("SELECT fn_user_tier(:u)"), {"u": ids["uid"]}).scalar() == "free"


def test_subscription_guards_and_tier(conn, ids):
    u, p, now = ids["uid"], ids["plan"], ids["now"]
    with pytest.raises(DBAPIError, match="valid paid period"):
        with conn.begin_nested():
            conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, cancel_at_period_end, created_at, updated_at) "
                              "VALUES (:u, :p, 'pro_active', 0, :n, :n)"), {"u": u, "p": p, "n": now})
    conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, current_period_start, current_period_end, cancel_at_period_end, created_at, updated_at) "
                      "VALUES (:u, :p, 'pro_active', :s, :e, 0, :s, :s)"), {"u": u, "p": p, "s": now, "e": now + timedelta(days=30)})
    assert conn.execute(text("SELECT fn_user_tier(:u)"), {"u": u}).scalar() == "pro"
    with pytest.raises(DBAPIError, match="cannot be extended"):
        with conn.begin_nested():
            conn.execute(text("UPDATE user_subscriptions SET current_period_end = current_period_end + INTERVAL 1 YEAR WHERE user_id=:u"), {"u": u})


def test_expire_procedure(conn, ids):
    u, p, now = ids["uid"], ids["plan"], ids["now"]
    conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, current_period_start, current_period_end, cancel_at_period_end, created_at, updated_at) "
                      "VALUES (:u, :p, 'cancelled', :s, :e, 1, :s, :s)"), {"u": u, "p": p, "s": now - timedelta(days=40), "e": now - timedelta(days=10)})
    conn.execute(text("CALL sp_expire_subscriptions(@n)"))
    assert conn.execute(text("SELECT @n")).scalar() >= 1
    with pytest.raises(DBAPIError, match="verified payment"):
        with conn.begin_nested():
            conn.execute(text("UPDATE user_subscriptions SET status='pro_active' WHERE user_id=:u AND status='pro_expired'"), {"u": u})


def test_quota_procedure(conn, ids):
    u = ids["uid"]
    results = []
    for _ in range(3):
        conn.execute(text("CALL sp_consume_quota(:u, 'routine_test', 2, @a, @c)"), {"u": u})
        results.append(tuple(conn.execute(text("SELECT @a, @c")).one()))
    assert results == [(1, 1), (1, 2), (0, 2)]


def test_application_audit_trigger_and_funnel(conn, ids):
    u, now = ids["uid"], ids["now"]
    conn.execute(text("INSERT INTO applications (user_id, company, job_title, status, created_at, updated_at) VALUES (:u,'Acme','Engineer','saved',:n,:n)"), {"u": u, "n": now})
    aid = conn.execute(text("SELECT MAX(id) FROM applications WHERE user_id=:u"), {"u": u}).scalar()
    conn.execute(text("UPDATE applications SET status='applied' WHERE id=:a"), {"a": aid})
    conn.execute(text("UPDATE applications SET status='interview' WHERE id=:a"), {"a": aid})
    hist = conn.execute(text("SELECT old_status, new_status FROM application_status_history WHERE application_id=:a ORDER BY id"), {"a": aid}).all()
    assert [tuple(h) for h in hist] == [(None, "saved"), ("saved", "applied"), ("applied", "interview")]
    with pytest.raises(DBAPIError):
        with conn.begin_nested():
            conn.execute(text("UPDATE applications SET status='hired' WHERE id=:a"), {"a": aid})  # CHECK constraint
    rows = conn.execute(text("CALL sp_application_funnel(:u)"), {"u": u}).mappings().all()
    assert [r["status"] for r in rows] == ["saved", "applied", "assessment", "interview", "offer", "rejected"]
    assert {r["status"]: r["total"] for r in rows}["interview"] == 1


def test_dashboard_procedure_and_views(conn, ids):
    row = conn.execute(text("CALL sp_dashboard_stats(:u)"), {"u": ids["uid"]}).mappings().one()
    assert row["applications"] >= 1 and row["tier"] in ("free", "pro")
    v = conn.execute(text("SELECT tier FROM v_user_subscription_status WHERE user_id=:u"), {"u": ids["uid"]}).scalar()
    assert v in ("free", "pro")
    assert conn.execute(text("SELECT COUNT(*) FROM v_application_summary WHERE user_id=:u"), {"u": ids["uid"]}).scalar() >= 1
