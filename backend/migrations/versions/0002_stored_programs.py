"""Stored programs: PL/pgSQL (PostgreSQL / Supabase) or MySQL routines, triggers, views

Revision ID: 0002
Revises: 0001
"""
from alembic import op

from app.database.sql_script import SCRIPTS, run_script

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

PG_DROP = """
DROP VIEW IF EXISTS v_user_subscription_status, v_application_summary, v_analysis_overview, v_payment_ledger;
DROP TRIGGER IF EXISTS trg_application_status_audit ON applications;
DROP TRIGGER IF EXISTS trg_payment_status_guard ON payments;
DROP TRIGGER IF EXISTS trg_analysis_score_guard ON resume_analyses;
DROP TRIGGER IF EXISTS trg_subscription_guard ON user_subscriptions;
DROP PROCEDURE IF EXISTS sp_daily_maintenance();
DROP FUNCTION IF EXISTS trg_fn_application_status_audit(), trg_fn_payment_status_guard(), trg_fn_analysis_score_guard(),
  trg_fn_subscription_guard(), sp_dashboard_stats(integer), sp_application_funnel(integer), sp_score_trend(integer, integer),
  sp_top_missing_skills(integer, integer), sp_consume_quota(integer, text, integer), sp_expire_subscriptions(),
  sp_cleanup_revoked_tokens(), sp_user_report(text), sp_platform_stats(), sp_revenue_report(date, date), sp_skill_demand(integer),
  fn_user_tier(integer), fn_ats_rating(double precision), fn_current_period(), fn_money(integer, text);
"""
MYSQL_OBJECTS = {
    "EVENT": ["ev_expire_subscriptions"],
    "VIEW": ["v_user_subscription_status", "v_application_summary", "v_analysis_overview", "v_payment_ledger"],
    "TRIGGER": ["trg_application_status_insert", "trg_application_status_update", "trg_payment_status_guard",
                "trg_analysis_score_guard", "trg_subscription_insert_guard", "trg_subscription_update_guard"],
    "PROCEDURE": ["sp_dashboard_stats", "sp_application_funnel", "sp_score_trend", "sp_top_missing_skills", "sp_consume_quota",
                  "sp_expire_subscriptions", "sp_cleanup_revoked_tokens", "sp_user_report", "sp_platform_stats",
                  "sp_revenue_report", "sp_skill_demand"],
    "FUNCTION": ["fn_user_tier", "fn_ats_rating", "fn_current_period", "fn_money"],
}


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name in SCRIPTS:
        run_script(bind, SCRIPTS[bind.dialect.name]["routines"])
    if bind.dialect.name == "postgresql":  # Supabase: keep tables away from the public REST API
        for t in ("users", "revoked_tokens", "resumes", "extracted_skills", "resume_versions", "job_descriptions",
                  "resume_analyses", "applications", "application_status_history", "interviews", "application_notes",
                  "subscription_plans", "user_subscriptions", "payments", "payment_transactions", "subscription_events",
                  "feature_usage", "career_reports", "roadmap_items", "saved_projects"):
            op.execute(f'ALTER TABLE "{t}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(PG_DROP)
    elif bind.dialect.name == "mysql":
        for kind, names in MYSQL_OBJECTS.items():
            for n in names:
                op.execute(f"DROP {kind} IF EXISTS {n}")
