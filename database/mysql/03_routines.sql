-- =====================================================================
-- AI Resume Analyzer - MySQL stored programs (MySQL's equivalent of PL/SQL)
--   functions, stored procedures, triggers, views and a scheduled event.
--
-- Install from the MySQL command line:
--     mysql -u resume_app -p resume_analyzer < database/mysql/03_routines.sql
-- or inside the mysql> prompt:
--     USE resume_analyzer;
--     SOURCE database/mysql/03_routines.sql;
--
-- Try them:  see database/mysql/05_cli_examples.sql
-- Requires MySQL 8.0.16+ (CHECK constraints, JSON_TABLE, window functions).
-- =====================================================================

-- ---------------------------------------------------------------------
-- FUNCTIONS
-- ---------------------------------------------------------------------
DROP FUNCTION IF EXISTS fn_user_tier;
DROP FUNCTION IF EXISTS fn_ats_rating;
DROP FUNCTION IF EXISTS fn_current_period;
DROP FUNCTION IF EXISTS fn_money;

DELIMITER $$

-- 'pro' while a paid subscription period is running, otherwise 'free'.
-- A cancelled subscription keeps Pro access until its period ends.
CREATE FUNCTION fn_user_tier(p_user_id INT)
RETURNS VARCHAR(10)
READS SQL DATA
DETERMINISTIC
BEGIN
  DECLARE v_count INT DEFAULT 0;
  SELECT COUNT(*) INTO v_count
    FROM user_subscriptions
   WHERE user_id = p_user_id
     AND status IN ('pro_active', 'cancelled')
     AND current_period_end > UTC_TIMESTAMP();
  RETURN IF(v_count > 0, 'pro', 'free');
END$$

-- Same bands as the ATS engine (app/ml/ats.py): 80 / 65 / 50.
CREATE FUNCTION fn_ats_rating(p_score DOUBLE)
RETURNS VARCHAR(20)
NO SQL
DETERMINISTIC
BEGIN
  RETURN CASE
    WHEN p_score IS NULL THEN NULL
    WHEN p_score >= 80 THEN 'Excellent'
    WHEN p_score >= 65 THEN 'Good'
    WHEN p_score >= 50 THEN 'Fair'
    ELSE 'Needs work'
  END;
END$$

-- Usage-quota period key, e.g. '2026-11'.
CREATE FUNCTION fn_current_period()
RETURNS CHAR(7)
NO SQL
NOT DETERMINISTIC
BEGIN
  RETURN DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m');
END$$

-- Minor units (paise) -> 'INR 299.00'
CREATE FUNCTION fn_money(p_amount INT, p_currency CHAR(3))
RETURNS VARCHAR(30)
NO SQL
DETERMINISTIC
BEGIN
  RETURN CONCAT(p_currency, ' ', FORMAT(p_amount / 100, 2));
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- STORED PROCEDURES (application)
-- ---------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_dashboard_stats;
DROP PROCEDURE IF EXISTS sp_application_funnel;
DROP PROCEDURE IF EXISTS sp_score_trend;
DROP PROCEDURE IF EXISTS sp_top_missing_skills;
DROP PROCEDURE IF EXISTS sp_consume_quota;
DROP PROCEDURE IF EXISTS sp_expire_subscriptions;
DROP PROCEDURE IF EXISTS sp_cleanup_revoked_tokens;

DELIMITER $$

-- Dashboard headline numbers for one user (one result set, one row).
CREATE PROCEDURE sp_dashboard_stats(IN p_user_id INT)
BEGIN
  SELECT
    (SELECT COUNT(*) FROM resumes WHERE user_id = p_user_id)                               AS resumes,
    (SELECT COUNT(*) FROM resume_versions WHERE user_id = p_user_id)                       AS versions,
    (SELECT COUNT(*) FROM resume_analyses WHERE user_id = p_user_id)                       AS analyses,
    (SELECT ROUND(AVG(ats_score), 1) FROM resume_analyses WHERE user_id = p_user_id)       AS avg_ats,
    (SELECT ROUND(MAX(ats_score), 1) FROM resume_analyses WHERE user_id = p_user_id)       AS best_ats,
    (SELECT ats_score FROM resume_analyses WHERE user_id = p_user_id
      ORDER BY created_at DESC, id DESC LIMIT 1)                                           AS latest_ats,
    (SELECT COUNT(*) FROM applications WHERE user_id = p_user_id)                          AS applications,
    (SELECT COUNT(*) FROM applications WHERE user_id = p_user_id
        AND status IN ('interview', 'offer'))                                              AS interviews_or_offers,
    (SELECT COUNT(*) FROM interviews i JOIN applications a ON a.id = i.application_id
      WHERE a.user_id = p_user_id AND i.scheduled_at >= UTC_TIMESTAMP())                   AS upcoming_interviews,
    fn_user_tier(p_user_id)                                                                AS tier;
END$$

-- Application pipeline in fixed stage order, with share of total.
CREATE PROCEDURE sp_application_funnel(IN p_user_id INT)
BEGIN
  SELECT s.status,
         COUNT(a.id) AS total,
         ROUND(100 * COUNT(a.id) / NULLIF((SELECT COUNT(*) FROM applications WHERE user_id = p_user_id), 0), 1) AS pct
    FROM (SELECT 'saved' AS status, 1 AS ord UNION ALL SELECT 'applied', 2 UNION ALL SELECT 'assessment', 3
          UNION ALL SELECT 'interview', 4 UNION ALL SELECT 'offer', 5 UNION ALL SELECT 'rejected', 6) s
    LEFT JOIN applications a ON a.status = s.status AND a.user_id = p_user_id
   GROUP BY s.status, s.ord
   ORDER BY s.ord;
END$$

-- Most recent analyses with a moving average (window function) for the trend chart.
CREATE PROCEDURE sp_score_trend(IN p_user_id INT, IN p_limit INT)
BEGIN
  SELECT * FROM (
    SELECT ra.id,
           ra.created_at,
           ROUND(ra.ats_score, 1) AS ats_score,
           ra.rating,
           COALESCE(jd.title, 'Untitled role') AS job_title,
           jd.company,
           ROUND(AVG(ra.ats_score) OVER (ORDER BY ra.created_at ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS moving_avg_3
      FROM resume_analyses ra
      JOIN job_descriptions jd ON jd.id = ra.job_description_id
     WHERE ra.user_id = p_user_id
     ORDER BY ra.created_at DESC
     LIMIT p_limit
  ) t ORDER BY t.created_at;
END$$

-- Skills most often missing across a user's analyses (reads the JSON result with JSON_TABLE).
CREATE PROCEDURE sp_top_missing_skills(IN p_user_id INT, IN p_limit INT)
BEGIN
  SELECT j.skill, COUNT(*) AS times_missing
    FROM resume_analyses ra,
         JSON_TABLE(ra.result, '$.skills.required.missing[*]' COLUMNS (skill VARCHAR(120) PATH '$')) AS j
   WHERE ra.user_id = p_user_id
   GROUP BY j.skill
   ORDER BY times_missing DESC, j.skill
   LIMIT p_limit;
END$$

-- Monthly quota check-and-increment.
--   p_limit NULL  => unlimited (always allowed, still counted)
--   p_allowed = 0 => quota exhausted, nothing incremented
-- Runs inside the caller's transaction (row locked with FOR UPDATE).
CREATE PROCEDURE sp_consume_quota(IN p_user_id INT, IN p_feature VARCHAR(60), IN p_limit INT,
                                  OUT p_allowed TINYINT, OUT p_used INT)
BEGIN
  DECLARE v_period CHAR(7) DEFAULT fn_current_period();
  DECLARE v_count INT DEFAULT NULL;

  SELECT `count` INTO v_count FROM feature_usage
   WHERE user_id = p_user_id AND feature = p_feature AND period = v_period
   FOR UPDATE;
  SET v_count = COALESCE(v_count, 0);

  IF p_limit IS NOT NULL AND v_count >= p_limit THEN
    SET p_allowed = 0;
    SET p_used = v_count;
  ELSE
    INSERT INTO feature_usage (user_id, feature, period, `count`)
         VALUES (p_user_id, p_feature, v_period, 1)
    ON DUPLICATE KEY UPDATE `count` = `count` + 1;
    SET p_allowed = 1;
    SET p_used = v_count + 1;
  END IF;
END$$

-- Flip subscriptions whose paid period has ended to 'pro_expired' and log an event per row.
CREATE PROCEDURE sp_expire_subscriptions(OUT p_expired INT)
BEGIN
  INSERT INTO subscription_events (user_id, subscription_id, event_type, payload, created_at)
  SELECT user_id, id, 'subscription.expired', JSON_OBJECT('source', 'sp_expire_subscriptions'), UTC_TIMESTAMP()
    FROM user_subscriptions
   WHERE status IN ('pro_active', 'cancelled') AND current_period_end <= UTC_TIMESTAMP();

  UPDATE user_subscriptions
     SET status = 'pro_expired', updated_at = UTC_TIMESTAMP()
   WHERE status IN ('pro_active', 'cancelled') AND current_period_end <= UTC_TIMESTAMP();
  SET p_expired = ROW_COUNT();
END$$

CREATE PROCEDURE sp_cleanup_revoked_tokens(OUT p_deleted INT)
BEGIN
  DELETE FROM revoked_tokens WHERE expires_at < UTC_TIMESTAMP();
  SET p_deleted = ROW_COUNT();
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- STORED PROCEDURES (command-line admin & reporting)
-- ---------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_user_report;
DROP PROCEDURE IF EXISTS sp_platform_stats;
DROP PROCEDURE IF EXISTS sp_revenue_report;
DROP PROCEDURE IF EXISTS sp_skill_demand;

DELIMITER $$

-- Everything about one user, by e-mail (four result sets).
CREATE PROCEDURE sp_user_report(IN p_email VARCHAR(255))
BEGIN
  DECLARE v_uid INT DEFAULT NULL;
  SELECT id INTO v_uid FROM users WHERE email = p_email;
  IF v_uid IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No user with that e-mail';
  END IF;

  SELECT u.id, u.email, u.full_name, u.created_at, fn_user_tier(u.id) AS tier,
         u.target_role, u.target_company
    FROM users u WHERE u.id = v_uid;

  CALL sp_dashboard_stats(v_uid);

  SELECT ra.id, ra.created_at, r.title AS resume, COALESCE(jd.title, '-') AS job, ra.ats_score, ra.rating, ra.fit_label
    FROM resume_analyses ra
    JOIN resumes r ON r.id = ra.resume_id
    JOIN job_descriptions jd ON jd.id = ra.job_description_id
   WHERE ra.user_id = v_uid
   ORDER BY ra.created_at DESC LIMIT 10;

  SELECT p.receipt_number, sp.name AS plan, fn_money(p.amount, p.currency) AS amount, p.status, p.provider, p.paid_at
    FROM payments p JOIN subscription_plans sp ON sp.id = p.plan_id
   WHERE p.user_id = v_uid ORDER BY p.created_at DESC;
END$$

-- Platform-wide numbers.
CREATE PROCEDURE sp_platform_stats()
BEGIN
  SELECT
    (SELECT COUNT(*) FROM users)                                                           AS users,
    (SELECT COUNT(DISTINCT user_id) FROM user_subscriptions
      WHERE status IN ('pro_active','cancelled') AND current_period_end > UTC_TIMESTAMP())  AS pro_users,
    (SELECT COUNT(*) FROM resumes)                                                         AS resumes,
    (SELECT COUNT(*) FROM resume_analyses)                                                 AS analyses,
    (SELECT ROUND(AVG(ats_score), 1) FROM resume_analyses)                                 AS avg_ats,
    (SELECT COUNT(*) FROM applications)                                                    AS applications,
    (SELECT fn_money(COALESCE(SUM(amount), 0), 'INR') FROM payments WHERE status = 'paid') AS revenue_paid;

  SELECT rating, COUNT(*) AS analyses FROM resume_analyses GROUP BY rating
   ORDER BY FIELD(rating, 'Excellent', 'Good', 'Fair', 'Needs work');
END$$

-- Paid and refunded totals per month and plan in a date range.
CREATE PROCEDURE sp_revenue_report(IN p_from DATE, IN p_to DATE)
BEGIN
  SELECT DATE_FORMAT(COALESCE(p.paid_at, p.created_at), '%Y-%m') AS month,
         sp.name AS plan,
         SUM(p.status = 'paid')     AS paid_count,
         SUM(p.status = 'refunded') AS refunded_count,
         fn_money(SUM(IF(p.status = 'paid', p.amount, 0)), MAX(p.currency))     AS paid_total,
         fn_money(SUM(IF(p.status = 'refunded', p.amount, 0)), MAX(p.currency)) AS refunded_total
    FROM payments p JOIN subscription_plans sp ON sp.id = p.plan_id
   WHERE DATE(COALESCE(p.paid_at, p.created_at)) BETWEEN p_from AND p_to
     AND p.status IN ('paid', 'refunded')
   GROUP BY month, sp.name
   ORDER BY month, sp.name;
END$$

-- Which skills job descriptions ask for most (across all users' analyses).
CREATE PROCEDURE sp_skill_demand(IN p_limit INT)
BEGIN
  SELECT j.skill,
         COUNT(*) AS times_required,
         SUM(JSON_CONTAINS(ra.result -> '$.skills.required.missing', JSON_QUOTE(j.skill))) AS times_missing
    FROM resume_analyses ra,
         JSON_TABLE(JSON_MERGE_PRESERVE(ra.result -> '$.skills.required.matched', ra.result -> '$.skills.required.missing'),
                    '$[*]' COLUMNS (skill VARCHAR(120) PATH '$')) AS j
   GROUP BY j.skill
   ORDER BY times_required DESC, j.skill
   LIMIT p_limit;
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- TRIGGERS
-- ---------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_application_status_insert;
DROP TRIGGER IF EXISTS trg_application_status_update;
DROP TRIGGER IF EXISTS trg_payment_status_guard;
DROP TRIGGER IF EXISTS trg_analysis_score_guard;
DROP TRIGGER IF EXISTS trg_subscription_insert_guard;
DROP TRIGGER IF EXISTS trg_subscription_update_guard;

DELIMITER $$

-- Audit trail of the application pipeline.
CREATE TRIGGER trg_application_status_insert
AFTER INSERT ON applications FOR EACH ROW
BEGIN
  INSERT INTO application_status_history (application_id, old_status, new_status, changed_at)
  VALUES (NEW.id, NULL, NEW.status, UTC_TIMESTAMP());
END$$

CREATE TRIGGER trg_application_status_update
AFTER UPDATE ON applications FOR EACH ROW
BEGIN
  IF NOT (OLD.status <=> NEW.status) THEN
    INSERT INTO application_status_history (application_id, old_status, new_status, changed_at)
    VALUES (NEW.id, OLD.status, NEW.status, UTC_TIMESTAMP());
  END IF;
END$$

-- Payments only move forward: created -> paid|failed, paid -> refunded.
CREATE TRIGGER trg_payment_status_guard
BEFORE UPDATE ON payments FOR EACH ROW
BEGIN
  IF OLD.status <> NEW.status AND NOT (
       (OLD.status = 'created' AND NEW.status IN ('paid', 'failed'))
    OR (OLD.status = 'failed'  AND NEW.status = 'paid')      -- late webhook confirming a retried payment
    OR (OLD.status = 'paid'    AND NEW.status = 'refunded')) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Illegal payment status transition';
  END IF;
  IF NEW.status = 'paid' AND NEW.provider_payment_id IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A paid payment needs a provider payment id';
  END IF;
END$$

-- Keep ATS scores in range and the rating consistent with the score.
CREATE TRIGGER trg_analysis_score_guard
BEFORE INSERT ON resume_analyses FOR EACH ROW
BEGIN
  IF NEW.ats_score < 0 OR NEW.ats_score > 100 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ATS score must be between 0 and 100';
  END IF;
  SET NEW.rating = fn_ats_rating(NEW.ats_score);
END$$

-- Pro rows must carry a real paid period; nobody can hand-edit a free user into Pro.
CREATE TRIGGER trg_subscription_insert_guard
BEFORE INSERT ON user_subscriptions FOR EACH ROW
BEGIN
  IF NEW.status IN ('pro_active', 'cancelled')
     AND (NEW.current_period_start IS NULL OR NEW.current_period_end IS NULL
          OR NEW.current_period_end <= NEW.current_period_start) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Pro subscriptions need a valid paid period';
  END IF;
END$$

CREATE TRIGGER trg_subscription_update_guard
BEFORE UPDATE ON user_subscriptions FOR EACH ROW
BEGIN
  IF OLD.status IN ('pro_expired', 'free', 'payment_pending') AND NEW.status IN ('pro_active', 'cancelled') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Pro can only be granted by a verified payment (new subscription row)';
  END IF;
  IF NEW.status IN ('pro_active', 'cancelled') AND NEW.current_period_end > OLD.current_period_end THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Subscription periods cannot be extended by editing; buy a new period';
  END IF;
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- VIEWS
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_user_subscription_status AS
SELECT u.id AS user_id, u.email, fn_user_tier(u.id) AS tier,
       (SELECT us.status FROM user_subscriptions us WHERE us.user_id = u.id ORDER BY us.id DESC LIMIT 1) AS latest_status,
       (SELECT MAX(us.current_period_end) FROM user_subscriptions us
         WHERE us.user_id = u.id AND us.status IN ('pro_active', 'cancelled')) AS pro_until
  FROM users u;

CREATE OR REPLACE VIEW v_application_summary AS
SELECT user_id, status, COUNT(*) AS total, MAX(updated_at) AS last_update
  FROM applications GROUP BY user_id, status;

CREATE OR REPLACE VIEW v_analysis_overview AS
SELECT ra.id, ra.user_id, u.email, r.title AS resume, COALESCE(jd.title, '-') AS job_title, jd.company,
       ra.ats_score, ra.rating, ra.semantic_score, ra.fit_label, ra.similarity_method, ra.created_at
  FROM resume_analyses ra
  JOIN users u ON u.id = ra.user_id
  JOIN resumes r ON r.id = ra.resume_id
  JOIN job_descriptions jd ON jd.id = ra.job_description_id;

CREATE OR REPLACE VIEW v_payment_ledger AS
SELECT p.id, p.receipt_number, u.email, sp.name AS plan, fn_money(p.amount, p.currency) AS amount,
       p.status, p.provider, p.provider_order_id, p.provider_payment_id, p.created_at, p.paid_at, p.refunded_at
  FROM payments p
  JOIN users u ON u.id = p.user_id
  JOIN subscription_plans sp ON sp.id = p.plan_id;

-- ---------------------------------------------------------------------
-- SCHEDULED EVENT (needs: SET GLOBAL event_scheduler = ON; see 01_create_database.sql)
-- ---------------------------------------------------------------------
DROP EVENT IF EXISTS ev_expire_subscriptions;
DELIMITER $$
CREATE EVENT ev_expire_subscriptions
  ON SCHEDULE EVERY 1 DAY STARTS (CURRENT_DATE + INTERVAL 1 DAY)
  COMMENT 'Daily: mark ended Pro periods as expired, purge expired revoked tokens'
DO
BEGIN
  CALL sp_expire_subscriptions(@expired);
  CALL sp_cleanup_revoked_tokens(@purged);
END$$
DELIMITER ;

SELECT 'Stored programs installed.' AS status;
