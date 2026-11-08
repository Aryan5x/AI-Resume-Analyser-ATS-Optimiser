# Database design (PostgreSQL / Supabase)

The application database is **PostgreSQL**, hosted on **Supabase** (`DATABASE_URL=postgresql+psycopg://…`).
The schema is normalised (3NF), every user-owned row carries `user_id` (indexed), and every API query filters by the
authenticated user. **Row Level Security is enabled on every table** (no policies), so Supabase's auto-generated REST
API can't touch application data; only the FastAPI backend, connecting as the database owner, can.

## Files

| File | What it does |
|---|---|
| `database/postgres/01_schema.sql` | all 20 tables, keys, CHECK constraints, indexes, RLS (generated from the ORM by `backend/scripts/export_schema.py`) |
| `database/postgres/02_routines.sql` | PL/pgSQL functions, a stored procedure, trigger functions + triggers, views |
| `database/postgres/03_seed.sql` | subscription plans |
| `database/postgres/04_cron.sql` | optional daily maintenance job with `pg_cron` (Supabase extension) |
| `database/postgres/05_examples.sql` | ready-to-run examples for the Supabase SQL editor or `psql` |
| `backend/scripts/setup_database.py` | runs 01-03 (and `--cron`) against `DATABASE_URL`, no `psql` needed |
| `backend/migrations/` | Alembic: `0001` tables, `0002` stored programs + RLS (`cd backend && alembic upgrade head`) |
| `database/mysql/` | MySQL variant: create-database script, schema, stored procedures / triggers / event, seed, CLI examples |

## Entity-relationship overview

```
users ─┬─< resumes ─┬─< extracted_skills
       │            ├─< resume_versions >─┐ (analysis_id, optional)
       │            └─< resume_analyses >─┼─ job_descriptions
       ├─< job_descriptions               │
       ├─< applications ─┬─< interviews   │ (resume_version_id, analysis_id optional)
       │                 ├─< application_notes
       │                 └─< application_status_history   (written by trigger)
       ├─< user_subscriptions >── subscription_plans
       ├─< payments >── subscription_plans
       │      └─< payment_transactions
       ├─< subscription_events          (webhook idempotency: provider_event_id UNIQUE)
       ├─< feature_usage                (UNIQUE user_id, feature, period)
       ├─< career_reports ──< roadmap_items
       └─< saved_projects
revoked_tokens (logout / JWT revocation)
```

## Tables

| Table | Purpose | Notable constraints |
|---|---|---|
| `users` | accounts (local or Supabase-linked) | `email` UNIQUE, `supabase_id` UNIQUE; bcrypt hash only for local accounts |
| `revoked_tokens` | logged-out JWT ids | PK `jti`, index on `expires_at` |
| `resumes` | uploaded file metadata, extracted text, parsed JSON, detected domain | CHECK `file_type IN ('pdf','docx')`; FK user ON DELETE CASCADE |
| `extracted_skills` | normalised skills per resume (parser or user-corrected) | UNIQUE (`resume_id`,`name`) |
| `resume_versions` | tailored copies (structured JSON + text) | FK resume CASCADE; optional FK analysis SET NULL |
| `job_descriptions` | pasted JDs and their parse | FK user CASCADE |
| `resume_analyses` | ATS score, rating, full explainable result JSON, model versions | CHECK `ats_score BETWEEN 0 AND 100`; index (`user_id`,`created_at`) |
| `applications` | tracked applications | CHECK status ∈ saved/applied/assessment/interview/offer/rejected |
| `application_status_history` | audit trail of status changes | written by triggers |
| `interviews`, `application_notes` | per application | FK CASCADE |
| `subscription_plans` | Free / Pro monthly / Pro yearly (prices from `.env`) | `code` UNIQUE; CHECK tier, price ≥ 0 |
| `user_subscriptions` | subscription periods and status | CHECK status ∈ free/pro_active/pro_expired/payment_pending/cancelled |
| `payments` | one row per gateway order | `provider_order_id` UNIQUE, `provider_payment_id` UNIQUE, `receipt_number` UNIQUE; CHECK status |
| `payment_transactions` | event log per payment (sanitised, never card data) | FK CASCADE |
| `subscription_events` | lifecycle + webhook events | `provider_event_id` UNIQUE (idempotency) |
| `feature_usage` | monthly quota counters | UNIQUE (`user_id`,`feature`,`period`) |
| `career_reports`, `roadmap_items`, `saved_projects` | Pro assistant output and progress tracking | CHECK priority / status values |

## Stored programs (PL/pgSQL): `database/postgres/02_routines.sql`

PL/pgSQL is PostgreSQL's procedural language, the closest relative of Oracle's PL/SQL.

| Type | Name | What it does | Used by |
|---|---|---|---|
| Function | `fn_user_tier(user_id)` | `'pro'` while a paid period is running | views, reports |
| Function | `fn_ats_rating(score)` | Excellent / Good / Fair / Needs work | trigger, reports |
| Function | `fn_current_period()` | `'YYYY-MM'` quota period | `sp_consume_quota` |
| Function | `fn_money(amount, currency)` | `'INR 2,499.00'` | reports, views |
| Table function | `sp_dashboard_stats(user_id)` | dashboard headline numbers | **API** `/api/dashboard/analytics` |
| Table function | `sp_application_funnel(user_id)` | pipeline counts in stage order | **API** dashboard |
| Table function | `sp_score_trend(user_id, n)` | recent scores + 3-run moving average (window function) | **API** dashboard |
| Table function | `sp_top_missing_skills(user_id, n)` | most-missed skills from the JSON results (`jsonb_array_elements_text`) | **API** dashboard (Pro) |
| Table function | `sp_consume_quota(user, feature, limit)` | atomic check-and-increment of Free-plan quotas (upsert + row lock) | **API** analyses / rewrites |
| Function | `sp_expire_subscriptions()` | flips ended Pro periods to `pro_expired` + logs events | maintenance |
| Function | `sp_cleanup_revoked_tokens()` | purges expired revoked tokens | maintenance |
| **Procedure** | `sp_daily_maintenance()` | `CALL`ed daily by the pg_cron job | `04_cron.sql` |
| Function | `sp_user_report(email)` | everything about one user as one JSON document | SQL editor |
| Table functions | `sp_platform_stats()`, `sp_revenue_report(from, to)`, `sp_skill_demand(n)` | platform reports | SQL editor |
| Trigger | `trg_application_status_audit` | writes `application_status_history` on insert / status change | automatic |
| Trigger | `trg_payment_status_guard` | payments only move forward (created→paid/failed, paid→refunded) | automatic |
| Trigger | `trg_analysis_score_guard` | rejects scores outside 0-100, sets the rating from the score | automatic |
| Trigger | `trg_subscription_guard` | Pro only with a real paid period; can't be hand-edited into Pro or extended | automatic |
| View | `v_user_subscription_status`, `v_application_summary`, `v_analysis_overview`, `v_payment_ledger` | reporting (`security_invoker`) | SQL editor |

Example (Supabase SQL editor or `psql "$DATABASE_URL"`):

```sql
SELECT * FROM sp_platform_stats();
SELECT jsonb_pretty(sp_user_report('you@example.com'));
SELECT * FROM sp_consume_quota(1, 'analyses_per_month', 15);
CALL sp_daily_maintenance();
SELECT * FROM v_payment_ledger ORDER BY created_at DESC LIMIT 5;
```

When the backend runs on PostgreSQL (or MySQL) with these programs installed, it calls them directly
(`backend/app/database/procedures.py`) and relies on the audit trigger; with SQLite (tests) or before the programs are
installed, equivalent ORM queries return the same shapes. Tests: `tests/test_postgres_routines.py` runs every function,
trigger, view and the RLS check on a real PostgreSQL; the whole API suite also runs on PostgreSQL via `TEST_DATABASE_URL`.

The MySQL variant (`database/mysql/03_routines.sql`) offers the same programs as MySQL stored procedures, functions,
triggers, views and an event, runnable from the `mysql` command line (see `database/mysql/05_cli_examples.sql`).
