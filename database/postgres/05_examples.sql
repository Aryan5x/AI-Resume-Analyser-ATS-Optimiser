-- =====================================================================
-- Try the PL/pgSQL programs (Supabase SQL editor or psql "$DATABASE_URL").
-- Replace the e-mail / ids with ones from your database: SELECT id, email FROM users;
-- =====================================================================

-- What is installed?
SELECT routine_name, routine_type FROM information_schema.routines
 WHERE routine_schema = 'public' AND (routine_name LIKE 'sp\_%' OR routine_name LIKE 'fn\_%') ORDER BY 1;
SELECT event_object_table AS "table", trigger_name, action_timing, string_agg(event_manipulation, ', ') AS events
  FROM information_schema.triggers WHERE trigger_schema = 'public' GROUP BY 1, 2, 3 ORDER BY 1;

-- Scalar functions
SELECT fn_ats_rating(83.4) AS rating_83, fn_ats_rating(57) AS rating_57, fn_money(249900, 'INR') AS yearly_price;
SELECT id, email, fn_user_tier(id) AS tier FROM users;

-- Platform reports
SELECT * FROM sp_platform_stats();
SELECT * FROM sp_revenue_report('2026-01-01', '2026-12-31');
SELECT * FROM sp_skill_demand(15);

-- Per-user reports (first user)
SELECT * FROM sp_dashboard_stats((SELECT min(id) FROM users));
SELECT * FROM sp_application_funnel((SELECT min(id) FROM users));
SELECT * FROM sp_score_trend((SELECT min(id) FROM users), 10);
SELECT * FROM sp_top_missing_skills((SELECT min(id) FROM users), 10);
SELECT jsonb_pretty(sp_user_report((SELECT email FROM users ORDER BY id LIMIT 1)));

-- Quota check (Free plan: 15 analyses / month), inside a transaction we roll back
BEGIN;
SELECT * FROM sp_consume_quota((SELECT min(id) FROM users), 'demo_feature', 2);
SELECT * FROM sp_consume_quota((SELECT min(id) FROM users), 'demo_feature', 2);
SELECT * FROM sp_consume_quota((SELECT min(id) FROM users), 'demo_feature', 2);   -- allowed = false
ROLLBACK;

-- Maintenance procedure (also scheduled daily by 04_cron.sql)
CALL sp_daily_maintenance();

-- Views
SELECT * FROM v_user_subscription_status;
SELECT * FROM v_analysis_overview ORDER BY created_at DESC LIMIT 10;
SELECT receipt_number, email, plan, amount, status FROM v_payment_ledger ORDER BY created_at DESC LIMIT 10;

-- Trigger demonstrations: each statement below is EXPECTED to fail (uncomment one at a time)
-- UPDATE payments SET status = 'created' WHERE status = 'paid';                              -- illegal payment transition
-- UPDATE user_subscriptions SET status = 'pro_active' WHERE status = 'pro_expired';          -- Pro only via payment
-- INSERT INTO user_subscriptions (user_id, plan_id, status, cancel_at_period_end, created_at, updated_at)
--   VALUES ((SELECT min(id) FROM users), 2, 'pro_active', false, now(), now());              -- no paid period

-- Audit trail written by trg_application_status_audit
SELECT h.application_id, a.company, h.old_status, h.new_status, h.changed_at
  FROM application_status_history h JOIN applications a ON a.id = h.application_id ORDER BY h.changed_at DESC LIMIT 20;
