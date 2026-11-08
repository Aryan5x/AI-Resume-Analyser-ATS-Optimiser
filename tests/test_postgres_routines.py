"""
PL/pgSQL stored programs (database/postgres/02_routines.sql) on a real PostgreSQL server.

Uses POSTGRES_TEST_URL (an EMPTY database you can wipe) or, if the `pgserver` package is installed,
a private local PostgreSQL instance. Skipped otherwise.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


def _url() -> str | None:
    if os.getenv("POSTGRES_TEST_URL"):
        return os.environ["POSTGRES_TEST_URL"]
    try:
        import pgserver
        import psycopg
    except ImportError:
        return None
    srv = pgserver.get_server(os.path.join(os.path.expanduser("~"), ".venvs", "pgdata-test"), cleanup_mode=None)
    base = srv.get_uri().rsplit("/", 1)[0]
    with psycopg.connect(f"{base}/postgres", autocommit=True) as c:
        c.execute("DROP DATABASE IF EXISTS resumeiq_routines_test")
        c.execute("CREATE DATABASE resumeiq_routines_test")
    return f"{base.replace('postgresql://', 'postgresql+psycopg://')}/resumeiq_routines_test"


@pytest.fixture(scope="module")
def conn():
    url = _url()
    if not url:
        pytest.skip("No PostgreSQL available (set POSTGRES_TEST_URL or pip install pgserver)")
    from app.database.sql_script import SCRIPTS, run_script
    eng = create_engine(url)
    for step in ("schema", "routines", "seed"):
        with eng.begin() as c:
            run_script(c, SCRIPTS["postgresql"][step])
    c = eng.connect()
    tx = c.begin()
    yield c
    tx.rollback()
    c.close()
    eng.dispose()


@pytest.fixture(scope="module")
def ids(conn):
    now = datetime.now(timezone.utc)
    uid = conn.execute(text("INSERT INTO users (email, password_hash, full_name, is_active, is_admin, email_verified, created_at, updated_at) "
                            "VALUES ('pg@example.com', 'x', 'PG Test', true, false, true, :n, :n) RETURNING id"), {"n": now}).scalar()
    plan = conn.execute(text("SELECT id FROM subscription_plans WHERE code = 'pro_monthly'")).scalar()
    return {"uid": uid, "plan": plan, "now": now}


def test_scalar_functions(conn, ids):
    assert tuple(conn.execute(text("SELECT fn_ats_rating(83), fn_ats_rating(66), fn_ats_rating(55), fn_ats_rating(10)")).one()) == \
        ("Excellent", "Good", "Fair", "Needs work")
    assert conn.execute(text("SELECT fn_money(249900, 'INR')")).scalar() == "INR 2,499.00"
    assert conn.execute(text("SELECT fn_user_tier(:u)"), {"u": ids["uid"]}).scalar() == "free"


def test_row_level_security_enabled_everywhere(conn, ids):
    off = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity")).scalars().all()
    assert off == []


def test_subscription_trigger_guards(conn, ids):
    u, p, now = ids["uid"], ids["plan"], ids["now"]
    with pytest.raises(DBAPIError, match="valid paid period"):
        with conn.begin_nested():
            conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, cancel_at_period_end, created_at, updated_at) "
                              "VALUES (:u, :p, 'pro_active', false, :n, :n)"), {"u": u, "p": p, "n": now})
    conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, current_period_start, current_period_end, cancel_at_period_end, created_at, updated_at) "
                      "VALUES (:u, :p, 'pro_active', :s, :e, false, :s, :s)"), {"u": u, "p": p, "s": now, "e": now + timedelta(days=30)})
    assert conn.execute(text("SELECT fn_user_tier(:u)"), {"u": u}).scalar() == "pro"
    with pytest.raises(DBAPIError, match="cannot be extended"):
        with conn.begin_nested():
            conn.execute(text("UPDATE user_subscriptions SET current_period_end = current_period_end + interval '1 year' WHERE user_id = :u"), {"u": u})


def test_expire_function_and_reactivation_guard(conn, ids):
    u, p, now = ids["uid"], ids["plan"], ids["now"]
    conn.execute(text("INSERT INTO user_subscriptions (user_id, plan_id, status, current_period_start, current_period_end, cancel_at_period_end, created_at, updated_at) "
                      "VALUES (:u, :p, 'cancelled', :s, :e, true, :s, :s)"), {"u": u, "p": p, "s": now - timedelta(days=40), "e": now - timedelta(days=10)})
    assert conn.execute(text("SELECT sp_expire_subscriptions()")).scalar() >= 1
    conn.execute(text("CALL sp_daily_maintenance()"))
    with pytest.raises(DBAPIError, match="verified payment"):
        with conn.begin_nested():
            conn.execute(text("UPDATE user_subscriptions SET status = 'pro_active' WHERE user_id = :u AND status = 'pro_expired'"), {"u": u})


def test_quota_function(conn, ids):
    rows = [tuple(conn.execute(text("SELECT allowed, used FROM sp_consume_quota(:u, 'pg_test', 2)"), {"u": ids["uid"]}).one()) for _ in range(3)]
    assert rows == [(True, 1), (True, 2), (False, 2)]
    unlimited = conn.execute(text("SELECT allowed FROM sp_consume_quota(:u, 'pg_test', NULL)"), {"u": ids["uid"]}).scalar()
    assert unlimited is True


def test_payment_guard(conn, ids):
    pid = conn.execute(text("INSERT INTO payments (user_id, plan_id, provider, provider_order_id, amount, currency, status, receipt_number, created_at) "
                            "VALUES (:u, :p, 'dev', 'order_pg_1', 29900, 'INR', 'created', 'RCPT-PG-1', now()) RETURNING id"),
                       {"u": ids["uid"], "p": ids["plan"]}).scalar()
    with pytest.raises(DBAPIError, match="provider payment id"):
        with conn.begin_nested():
            conn.execute(text("UPDATE payments SET status = 'paid' WHERE id = :i"), {"i": pid})
    conn.execute(text("UPDATE payments SET status = 'paid', provider_payment_id = 'pay_pg_1' WHERE id = :i"), {"i": pid})
    with pytest.raises(DBAPIError, match="Illegal payment status"):
        with conn.begin_nested():
            conn.execute(text("UPDATE payments SET status = 'created' WHERE id = :i"), {"i": pid})


def test_application_audit_trigger_funnel_and_dashboard(conn, ids):
    u = ids["uid"]
    aid = conn.execute(text("INSERT INTO applications (user_id, company, job_title, status, created_at, updated_at) "
                            "VALUES (:u, 'Acme', 'Engineer', 'saved', now(), now()) RETURNING id"), {"u": u}).scalar()
    conn.execute(text("UPDATE applications SET status = 'applied' WHERE id = :a"), {"a": aid})
    conn.execute(text("UPDATE applications SET status = 'interview' WHERE id = :a"), {"a": aid})
    hist = conn.execute(text("SELECT old_status, new_status FROM application_status_history WHERE application_id = :a ORDER BY id"), {"a": aid}).all()
    assert [tuple(h) for h in hist] == [(None, "saved"), ("saved", "applied"), ("applied", "interview")]
    funnel = conn.execute(text("SELECT * FROM sp_application_funnel(:u)"), {"u": u}).mappings().all()
    assert [f["status"] for f in funnel] == ["saved", "applied", "assessment", "interview", "offer", "rejected"]
    stats = conn.execute(text("SELECT * FROM sp_dashboard_stats(:u)"), {"u": u}).mappings().one()
    assert stats["applications"] == 1 and stats["interviews_or_offers"] == 1


def test_analysis_trigger_json_functions_and_report(conn, ids):
    u = ids["uid"]
    rid = conn.execute(text("INSERT INTO resumes (user_id, title, original_filename, file_type, file_path, file_size, raw_text, parsed, parse_warnings, user_corrected, created_at, updated_at) "
                            "VALUES (:u, 'R', 'r.pdf', 'pdf', '/x', 1, 'text', '{}', '[]', false, now(), now()) RETURNING id"), {"u": u}).scalar()
    jid = conn.execute(text("INSERT INTO job_descriptions (user_id, title, text, parsed, created_at, updated_at) VALUES (:u, 'ML Engineer', 'jd', '{}', now(), now()) RETURNING id"), {"u": u}).scalar()
    result = '{"skills": {"required": {"matched": ["Python"], "missing": ["Kubernetes", "PyTorch"]}}}'
    conn.execute(text("INSERT INTO resume_analyses (user_id, resume_id, job_description_id, ats_score, rating, result, model_versions, created_at) "
                      "VALUES (:u, :r, :j, 71.5, 'ignored', CAST(:res AS json), '{}', now())"), {"u": u, "r": rid, "j": jid, "res": result})
    assert conn.execute(text("SELECT rating FROM resume_analyses WHERE resume_id = :r"), {"r": rid}).scalar() == "Good"  # set by trigger
    with pytest.raises(DBAPIError, match="between 0 and 100"):
        with conn.begin_nested():
            conn.execute(text("INSERT INTO resume_analyses (user_id, resume_id, job_description_id, ats_score, rating, result, model_versions, created_at) "
                              "VALUES (:u, :r, :j, 140, 'x', '{}', '{}', now())"), {"u": u, "r": rid, "j": jid})
    missing = conn.execute(text("SELECT skill FROM sp_top_missing_skills(:u, 5)"), {"u": u}).scalars().all()
    assert set(missing) == {"Kubernetes", "PyTorch"}
    trend = conn.execute(text("SELECT * FROM sp_score_trend(:u, 5)"), {"u": u}).mappings().all()
    assert float(trend[-1]["ats_score"]) == 71.5
    report = conn.execute(text("SELECT sp_user_report('pg@example.com')")).scalar()
    assert report["user"]["email"] == "pg@example.com" and report["recent_analyses"][0]["rating"] == "Good"
    demand = conn.execute(text("SELECT * FROM sp_skill_demand(5)")).mappings().all()
    assert {d["skill"] for d in demand} == {"Python", "Kubernetes", "PyTorch"}
    assert conn.execute(text("SELECT count(*) FROM v_analysis_overview WHERE user_id = :u"), {"u": u}).scalar() == 1
