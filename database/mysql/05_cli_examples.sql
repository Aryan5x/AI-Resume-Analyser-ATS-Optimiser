-- =====================================================================
-- Using the stored programs from the MySQL command line
--
--   mysql -u resume_app -p resume_analyzer
--   mysql> SOURCE database/mysql/05_cli_examples.sql;      -- runs everything below
--
-- or copy any single statement into the mysql> prompt.
-- Replace the e-mail / ids with ones from your own database
-- (SELECT id, email FROM users;).
-- =====================================================================
USE resume_analyzer;

-- What is installed?
SHOW PROCEDURE STATUS WHERE Db = 'resume_analyzer';
SHOW FUNCTION  STATUS WHERE Db = 'resume_analyzer';
SHOW TRIGGERS;
SHOW EVENTS;

-- Functions
SELECT fn_ats_rating(83.4) AS rating_83, fn_ats_rating(57) AS rating_57, fn_money(249900, 'INR') AS yearly_price;
SELECT id, email, fn_user_tier(id) AS tier FROM users;

-- Platform-wide reports
CALL sp_platform_stats();
CALL sp_revenue_report('2026-01-01', '2026-12-31');
CALL sp_skill_demand(15);

-- Per-user reports (first user in the table)
SET @uid   = (SELECT MIN(id) FROM users);
SET @email = (SELECT email FROM users WHERE id = @uid);
CALL sp_user_report(@email);
CALL sp_dashboard_stats(@uid);
CALL sp_application_funnel(@uid);
CALL sp_score_trend(@uid, 10);
CALL sp_top_missing_skills(@uid, 10);

-- Quota check with OUT parameters (free plan: 15 analyses / month)
CALL sp_consume_quota(@uid, 'cli_demo_feature', 3, @allowed, @used);
SELECT @allowed AS allowed, @used AS used_this_month;
DELETE FROM feature_usage WHERE feature = 'cli_demo_feature';   -- tidy up the demo row

-- Maintenance (also run daily by the event ev_expire_subscriptions)
CALL sp_expire_subscriptions(@expired);
CALL sp_cleanup_revoked_tokens(@purged);
SELECT @expired AS subscriptions_expired, @purged AS tokens_purged;

-- Views
SELECT * FROM v_user_subscription_status;
SELECT * FROM v_application_summary WHERE user_id = @uid;
SELECT id, email, resume, job_title, ats_score, rating, created_at FROM v_analysis_overview ORDER BY created_at DESC LIMIT 10;
SELECT receipt_number, email, plan, amount, status, provider FROM v_payment_ledger ORDER BY created_at DESC LIMIT 10;

-- Trigger demonstrations (each statement below is EXPECTED to fail with SQLSTATE 45000;
-- uncomment one at a time to see the guard in action):
-- UPDATE payments SET status = 'created' WHERE status = 'paid' LIMIT 1;                 -- illegal payment transition
-- UPDATE user_subscriptions SET status = 'pro_active' WHERE status = 'pro_expired' LIMIT 1;  -- Pro only via payment
-- INSERT INTO user_subscriptions (user_id, plan_id, status, cancel_at_period_end, created_at, updated_at)
--   VALUES (@uid, 2, 'pro_active', 0, NOW(), NOW());                                    -- Pro row without a paid period

-- Status-change audit trail written by trg_application_status_update
SELECT h.application_id, a.company, h.old_status, h.new_status, h.changed_at
  FROM application_status_history h JOIN applications a ON a.id = h.application_id
 ORDER BY h.changed_at DESC LIMIT 20;
