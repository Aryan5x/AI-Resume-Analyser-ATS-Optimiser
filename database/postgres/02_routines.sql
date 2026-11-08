-- =====================================================================
-- AI Resume Analyzer - PostgreSQL stored programs in PL/pgSQL
-- (PostgreSQL's procedural language, the closest relative of Oracle PL/SQL)
--   functions, a procedure, trigger functions + triggers, and views.
--
-- Run after 01_schema.sql, in the Supabase SQL editor, with psql:
--     psql "$DATABASE_URL" -f database/postgres/02_routines.sql
-- or with:  python backend/scripts/setup_database.py
-- Try them: database/postgres/05_examples.sql
-- =====================================================================

-- ---------------------------------------------------------------------
-- SCALAR FUNCTIONS
-- ---------------------------------------------------------------------

-- 'pro' while a paid subscription period is running, otherwise 'free'.
-- A cancelled subscription keeps Pro access until its period ends.
CREATE OR REPLACE FUNCTION fn_user_tier(p_user_id integer)
RETURNS text LANGUAGE plpgsql STABLE AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM user_subscriptions
              WHERE user_id = p_user_id
                AND status IN ('pro_active', 'cancelled')
                AND current_period_end > now()) THEN
    RETURN 'pro';
  END IF;
  RETURN 'free';
END;
$$;

-- Same bands as the ATS engine (app/ml/ats.py): 80 / 65 / 50.
CREATE OR REPLACE FUNCTION fn_ats_rating(p_score double precision)
RETURNS text LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  RETURN CASE
    WHEN p_score IS NULL THEN NULL
    WHEN p_score >= 80 THEN 'Excellent'
    WHEN p_score >= 65 THEN 'Good'
    WHEN p_score >= 50 THEN 'Fair'
    ELSE 'Needs work'
  END;
END;
$$;

-- Usage-quota period key, e.g. '2026-11'.
CREATE OR REPLACE FUNCTION fn_current_period()
RETURNS text LANGUAGE sql STABLE AS $$ SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM') $$;

-- Minor units (paise) -> 'INR 2,499.00'
CREATE OR REPLACE FUNCTION fn_money(p_amount integer, p_currency text)
RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT p_currency || ' ' || to_char(p_amount / 100.0, 'FM999,999,990.00')
$$;

-- ---------------------------------------------------------------------
-- TABLE FUNCTIONS used by the API (/api/dashboard/analytics, quotas)
-- ---------------------------------------------------------------------

-- Dashboard headline numbers for one user.
CREATE OR REPLACE FUNCTION sp_dashboard_stats(p_user_id integer)
RETURNS TABLE (resumes bigint, versions bigint, analyses bigint, avg_ats numeric, best_ats numeric, latest_ats double precision,
               applications bigint, interviews_or_offers bigint, upcoming_interviews bigint, tier text)
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN QUERY SELECT
    (SELECT count(*) FROM resumes r WHERE r.user_id = p_user_id),
    (SELECT count(*) FROM resume_versions v WHERE v.user_id = p_user_id),
    (SELECT count(*) FROM resume_analyses a WHERE a.user_id = p_user_id),
    (SELECT round(avg(a.ats_score)::numeric, 1) FROM resume_analyses a WHERE a.user_id = p_user_id),
    (SELECT round(max(a.ats_score)::numeric, 1) FROM resume_analyses a WHERE a.user_id = p_user_id),
    (SELECT a.ats_score FROM resume_analyses a WHERE a.user_id = p_user_id ORDER BY a.created_at DESC, a.id DESC LIMIT 1),
    (SELECT count(*) FROM applications ap WHERE ap.user_id = p_user_id),
    (SELECT count(*) FROM applications ap WHERE ap.user_id = p_user_id AND ap.status IN ('interview', 'offer')),
    (SELECT count(*) FROM interviews i JOIN applications ap ON ap.id = i.application_id
      WHERE ap.user_id = p_user_id AND i.scheduled_at >= now()),
    fn_user_tier(p_user_id);
END;
$$;

-- Application pipeline in fixed stage order, with share of total.
CREATE OR REPLACE FUNCTION sp_application_funnel(p_user_id integer)
RETURNS TABLE (status text, total bigint, pct numeric)
LANGUAGE sql STABLE AS $$
  WITH stages(status, ord) AS (VALUES ('saved', 1), ('applied', 2), ('assessment', 3), ('interview', 4), ('offer', 5), ('rejected', 6)),
       tot AS (SELECT count(*)::numeric AS n FROM applications WHERE user_id = p_user_id)
  SELECT s.status, count(a.id), CASE WHEN (SELECT n FROM tot) > 0 THEN round(100 * count(a.id) / (SELECT n FROM tot), 1) END
    FROM stages s LEFT JOIN applications a ON a.status = s.status AND a.user_id = p_user_id
   GROUP BY s.status, s.ord ORDER BY s.ord
$$;

-- Most recent analyses with a 3-run moving average (window function), oldest first.
CREATE OR REPLACE FUNCTION sp_score_trend(p_user_id integer, p_limit integer)
RETURNS TABLE (id integer, created_at timestamptz, ats_score numeric, rating text, job_title text, company text, moving_avg_3 numeric)
LANGUAGE sql STABLE AS $$
  SELECT t.* FROM (
    SELECT ra.id, ra.created_at, round(ra.ats_score::numeric, 1), ra.rating::text,
           coalesce(jd.title, 'Untitled role')::text, jd.company::text,
           round(avg(ra.ats_score) OVER (ORDER BY ra.created_at ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)::numeric, 1)
      FROM resume_analyses ra JOIN job_descriptions jd ON jd.id = ra.job_description_id
     WHERE ra.user_id = p_user_id
     ORDER BY ra.created_at DESC LIMIT p_limit) t
  ORDER BY t.created_at
$$;

-- Skills most often missing across a user's analyses (reads the JSON result).
CREATE OR REPLACE FUNCTION sp_top_missing_skills(p_user_id integer, p_limit integer)
RETURNS TABLE (skill text, times_missing bigint)
LANGUAGE sql STABLE AS $$
  SELECT s.skill, count(*)
    FROM resume_analyses ra,
         LATERAL jsonb_array_elements_text(coalesce(ra.result::jsonb #> '{skills,required,missing}', '[]'::jsonb)) AS s(skill)
   WHERE ra.user_id = p_user_id
   GROUP BY s.skill ORDER BY count(*) DESC, s.skill LIMIT p_limit
$$;

-- Monthly quota check-and-increment, atomic under concurrency (row lock / upsert).
--   p_limit NULL => unlimited (always allowed, still counted)
CREATE OR REPLACE FUNCTION sp_consume_quota(p_user_id integer, p_feature text, p_limit integer)
RETURNS TABLE (allowed boolean, used integer)
LANGUAGE plpgsql AS $$
DECLARE
  v_period text := fn_current_period();
  v_count  integer;
BEGIN
  INSERT INTO feature_usage (user_id, feature, period, count) VALUES (p_user_id, p_feature, v_period, 0)
  ON CONFLICT (user_id, feature, period) DO NOTHING;
  SELECT fu.count INTO v_count FROM feature_usage fu
   WHERE fu.user_id = p_user_id AND fu.feature = p_feature AND fu.period = v_period FOR UPDATE;
  IF p_limit IS NOT NULL AND v_count >= p_limit THEN
    RETURN QUERY SELECT false, v_count;
  ELSE
    UPDATE feature_usage fu SET count = fu.count + 1
     WHERE fu.user_id = p_user_id AND fu.feature = p_feature AND fu.period = v_period;
    RETURN QUERY SELECT true, v_count + 1;
  END IF;
END;
$$;

-- Flip subscriptions whose paid period has ended to 'pro_expired' and log an event per row.
CREATE OR REPLACE FUNCTION sp_expire_subscriptions()
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  INSERT INTO subscription_events (user_id, subscription_id, event_type, payload, created_at)
  SELECT user_id, id, 'subscription.expired', '{"source": "sp_expire_subscriptions"}'::json, now()
    FROM user_subscriptions
   WHERE status IN ('pro_active', 'cancelled') AND current_period_end <= now();
  UPDATE user_subscriptions SET status = 'pro_expired', updated_at = now()
   WHERE status IN ('pro_active', 'cancelled') AND current_period_end <= now();
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END;
$$;

CREATE OR REPLACE FUNCTION sp_cleanup_revoked_tokens()
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
  DELETE FROM revoked_tokens WHERE expires_at < now();
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END;
$$;

-- A true stored PROCEDURE (CALL sp_daily_maintenance();) used by the pg_cron job in 04_cron.sql.
CREATE OR REPLACE PROCEDURE sp_daily_maintenance()
LANGUAGE plpgsql AS $$
DECLARE e integer; t integer;
BEGIN
  e := sp_expire_subscriptions();
  t := sp_cleanup_revoked_tokens();
  RAISE NOTICE 'daily maintenance: % subscriptions expired, % revoked tokens purged', e, t;
END;
$$;

-- ---------------------------------------------------------------------
-- REPORTING FUNCTIONS (SQL editor / psql)
-- ---------------------------------------------------------------------

-- Everything about one user, by e-mail, as one JSON document.
CREATE OR REPLACE FUNCTION sp_user_report(p_email text)
RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE v_uid integer;
BEGIN
  SELECT id INTO v_uid FROM users WHERE email = lower(p_email);
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'No user with e-mail %', p_email USING ERRCODE = 'no_data_found';
  END IF;
  RETURN jsonb_build_object(
    'user', (SELECT to_jsonb(x) FROM (SELECT id, email, full_name, created_at, fn_user_tier(id) AS tier, target_role, target_company
                                        FROM users WHERE id = v_uid) x),
    'stats', (SELECT to_jsonb(s) FROM sp_dashboard_stats(v_uid) s),
    'recent_analyses', (SELECT coalesce(jsonb_agg(to_jsonb(a)), '[]') FROM (
        SELECT ra.id, ra.created_at, r.title AS resume, coalesce(jd.title, '-') AS job, ra.ats_score, ra.rating, ra.fit_label
          FROM resume_analyses ra JOIN resumes r ON r.id = ra.resume_id JOIN job_descriptions jd ON jd.id = ra.job_description_id
         WHERE ra.user_id = v_uid ORDER BY ra.created_at DESC LIMIT 10) a),
    'payments', (SELECT coalesce(jsonb_agg(to_jsonb(p)), '[]') FROM (
        SELECT pm.receipt_number, sp.name AS plan, fn_money(pm.amount, pm.currency) AS amount, pm.status, pm.provider, pm.paid_at
          FROM payments pm JOIN subscription_plans sp ON sp.id = pm.plan_id
         WHERE pm.user_id = v_uid ORDER BY pm.created_at DESC) p));
END;
$$;

CREATE OR REPLACE FUNCTION sp_platform_stats()
RETURNS TABLE (users bigint, pro_users bigint, resumes bigint, analyses bigint, avg_ats numeric, applications bigint, revenue_paid text)
LANGUAGE sql STABLE AS $$
  SELECT (SELECT count(*) FROM users),
         (SELECT count(DISTINCT user_id) FROM user_subscriptions WHERE status IN ('pro_active', 'cancelled') AND current_period_end > now()),
         (SELECT count(*) FROM resumes),
         (SELECT count(*) FROM resume_analyses),
         (SELECT round(avg(ats_score)::numeric, 1) FROM resume_analyses),
         (SELECT count(*) FROM applications),
         (SELECT fn_money(coalesce(sum(amount), 0)::integer, 'INR') FROM payments WHERE status = 'paid')
$$;

CREATE OR REPLACE FUNCTION sp_revenue_report(p_from date, p_to date)
RETURNS TABLE (month text, plan text, paid_count bigint, refunded_count bigint, paid_total text, refunded_total text)
LANGUAGE sql STABLE AS $$
  SELECT to_char(coalesce(p.paid_at, p.created_at), 'YYYY-MM'), sp.name::text,
         count(*) FILTER (WHERE p.status = 'paid'), count(*) FILTER (WHERE p.status = 'refunded'),
         fn_money(coalesce(sum(p.amount) FILTER (WHERE p.status = 'paid'), 0)::integer, max(p.currency)),
         fn_money(coalesce(sum(p.amount) FILTER (WHERE p.status = 'refunded'), 0)::integer, max(p.currency))
    FROM payments p JOIN subscription_plans sp ON sp.id = p.plan_id
   WHERE coalesce(p.paid_at, p.created_at)::date BETWEEN p_from AND p_to AND p.status IN ('paid', 'refunded')
   GROUP BY 1, 2 ORDER BY 1, 2
$$;

CREATE OR REPLACE FUNCTION sp_skill_demand(p_limit integer)
RETURNS TABLE (skill text, times_required bigint, times_missing bigint)
LANGUAGE sql STABLE AS $$
  SELECT s.skill, count(*), count(*) FILTER (WHERE s.missing)
    FROM resume_analyses ra,
         LATERAL (SELECT m, false FROM jsonb_array_elements_text(coalesce(ra.result::jsonb #> '{skills,required,matched}', '[]')) m
                  UNION ALL
                  SELECT m, true FROM jsonb_array_elements_text(coalesce(ra.result::jsonb #> '{skills,required,missing}', '[]')) m) AS s(skill, missing)
   GROUP BY s.skill ORDER BY count(*) DESC, s.skill LIMIT p_limit
$$;

-- ---------------------------------------------------------------------
-- TRIGGERS
-- ---------------------------------------------------------------------

-- Audit trail of the application pipeline.
CREATE OR REPLACE FUNCTION trg_fn_application_status_audit()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status THEN
    INSERT INTO application_status_history (application_id, old_status, new_status, changed_at)
    VALUES (NEW.id, CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END, NEW.status, now());
  END IF;
  RETURN NULL;
END;
$$;
DROP TRIGGER IF EXISTS trg_application_status_audit ON applications;
CREATE TRIGGER trg_application_status_audit AFTER INSERT OR UPDATE OF status ON applications
  FOR EACH ROW EXECUTE FUNCTION trg_fn_application_status_audit();

-- Payments only move forward: created -> paid|failed, failed -> paid (late webhook), paid -> refunded.
CREATE OR REPLACE FUNCTION trg_fn_payment_status_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status <> NEW.status AND NOT (
       (OLD.status = 'created' AND NEW.status IN ('paid', 'failed'))
    OR (OLD.status = 'failed'  AND NEW.status = 'paid')
    OR (OLD.status = 'paid'    AND NEW.status = 'refunded')) THEN
    RAISE EXCEPTION 'Illegal payment status transition % -> %', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'paid' AND NEW.provider_payment_id IS NULL THEN
    RAISE EXCEPTION 'A paid payment needs a provider payment id' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_payment_status_guard ON payments;
CREATE TRIGGER trg_payment_status_guard BEFORE UPDATE ON payments
  FOR EACH ROW EXECUTE FUNCTION trg_fn_payment_status_guard();

-- Keep ATS scores in range and the rating consistent with the score.
CREATE OR REPLACE FUNCTION trg_fn_analysis_score_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.ats_score < 0 OR NEW.ats_score > 100 THEN
    RAISE EXCEPTION 'ATS score must be between 0 and 100 (got %)', NEW.ats_score USING ERRCODE = 'check_violation';
  END IF;
  NEW.rating := fn_ats_rating(NEW.ats_score);
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_analysis_score_guard ON resume_analyses;
CREATE TRIGGER trg_analysis_score_guard BEFORE INSERT ON resume_analyses
  FOR EACH ROW EXECUTE FUNCTION trg_fn_analysis_score_guard();

-- Pro rows need a real paid period; nobody can hand-edit a user into Pro or extend a period.
CREATE OR REPLACE FUNCTION trg_fn_subscription_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IN ('pro_active', 'cancelled') THEN
    IF NEW.current_period_start IS NULL OR NEW.current_period_end IS NULL OR NEW.current_period_end <= NEW.current_period_start THEN
      RAISE EXCEPTION 'Pro subscriptions need a valid paid period' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' THEN
      IF OLD.status IN ('pro_expired', 'free', 'payment_pending') THEN
        RAISE EXCEPTION 'Pro can only be granted by a verified payment (new subscription row)' USING ERRCODE = 'check_violation';
      END IF;
      IF NEW.current_period_end > OLD.current_period_end THEN
        RAISE EXCEPTION 'Subscription periods cannot be extended by editing; buy a new period' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_subscription_guard ON user_subscriptions;
CREATE TRIGGER trg_subscription_guard BEFORE INSERT OR UPDATE ON user_subscriptions
  FOR EACH ROW EXECUTE FUNCTION trg_fn_subscription_guard();

-- ---------------------------------------------------------------------
-- VIEWS (security_invoker so RLS applies to whoever queries them)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_user_subscription_status WITH (security_invoker = true) AS
SELECT u.id AS user_id, u.email, fn_user_tier(u.id) AS tier,
       (SELECT us.status FROM user_subscriptions us WHERE us.user_id = u.id ORDER BY us.id DESC LIMIT 1) AS latest_status,
       (SELECT max(us.current_period_end) FROM user_subscriptions us
         WHERE us.user_id = u.id AND us.status IN ('pro_active', 'cancelled')) AS pro_until
  FROM users u;

CREATE OR REPLACE VIEW v_application_summary WITH (security_invoker = true) AS
SELECT user_id, status, count(*) AS total, max(updated_at) AS last_update FROM applications GROUP BY user_id, status;

CREATE OR REPLACE VIEW v_analysis_overview WITH (security_invoker = true) AS
SELECT ra.id, ra.user_id, u.email, r.title AS resume, coalesce(jd.title, '-') AS job_title, jd.company,
       ra.ats_score, ra.rating, ra.semantic_score, ra.fit_label, ra.similarity_method, ra.created_at
  FROM resume_analyses ra JOIN users u ON u.id = ra.user_id JOIN resumes r ON r.id = ra.resume_id
  JOIN job_descriptions jd ON jd.id = ra.job_description_id;

CREATE OR REPLACE VIEW v_payment_ledger WITH (security_invoker = true) AS
SELECT p.id, p.receipt_number, u.email, sp.name AS plan, fn_money(p.amount, p.currency) AS amount, p.status, p.provider,
       p.provider_order_id, p.provider_payment_id, p.created_at, p.paid_at, p.refunded_at
  FROM payments p JOIN users u ON u.id = p.user_id JOIN subscription_plans sp ON sp.id = p.plan_id;

-- Hardening for every program defined above (and only those):
--   * pin search_path so a caller can't shadow a table/function with a same-named object in another schema;
--   * drop the default EXECUTE grant to PUBLIC; the backend connects as the owner and keeps access.
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT p.oid::regprocedure AS sig, p.prokind
             FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public' AND p.proname ~ '^(fn_|sp_|trg_fn_)'
  LOOP
    EXECUTE format('ALTER %s %s SET search_path = public, pg_temp',
                   CASE WHEN r.prokind = 'p' THEN 'PROCEDURE' ELSE 'FUNCTION' END, r.sig);
    EXECUTE format('REVOKE EXECUTE ON %s %s FROM PUBLIC',
                   CASE WHEN r.prokind = 'p' THEN 'PROCEDURE' ELSE 'FUNCTION' END, r.sig);
  END LOOP;
END $$;

-- Supabase exposes the public schema over REST: keep these programs away from the anon/authenticated roles.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
    REVOKE ALL ON v_user_subscription_status, v_application_summary, v_analysis_overview, v_payment_ledger FROM anon, authenticated;
  END IF;
END $$;
