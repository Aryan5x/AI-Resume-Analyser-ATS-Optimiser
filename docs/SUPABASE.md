# Connecting Supabase (Auth + PostgreSQL)

ResumeIQ uses **Supabase Auth** for sign-up / sign-in (Supabase sends the real verification and
password-reset e-mails) and **Supabase PostgreSQL** as the application database (tables, PL/pgSQL
functions, triggers and views from `database/postgres/`).

Without Supabase settings the app falls back to its built-in login and a local SQLite file, so
everything also runs offline for development and tests.

## 1. Create a project
Create a free project at <https://supabase.com/dashboard> (pick a region close to you and save the
database password you choose).

## 2. Fill in `.env` (project root, git-ignored)

| `.env` key | Where to find it in the Supabase dashboard |
|---|---|
| `SUPABASE_URL` | Project Settings → API → Project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_ANON_KEY` | Project Settings → API → `anon` / publishable key (public, safe in the browser) |
| `DATABASE_URL` | **Connect** button → Session pooler (port 5432). Use the `postgresql+psycopg://` scheme and add `?sslmode=require`, e.g. `postgresql+psycopg://postgres.<ref>:<db-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require` |
| `SUPABASE_SERVICE_ROLE_KEY` *(optional)* | Project Settings → API → `service_role` key. **Server only, never in the frontend.** Lets "Delete account" also remove the Supabase auth user. |
| `SUPABASE_JWT_SECRET` *(only for old projects)* | Only if your project still signs tokens with the legacy HS256 secret. New projects use asymmetric signing keys, which the backend fetches automatically from `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`. |

`AUTH_PROVIDER` can stay unset: it switches to Supabase automatically when `SUPABASE_URL` and
`SUPABASE_ANON_KEY` are present.

## 3. Create the database objects

```bash
python backend/scripts/setup_database.py          # tables (RLS on) + PL/pgSQL programs + plans
python backend/scripts/setup_database.py --cron   # optional: daily maintenance (enable the pg_cron extension first)
```

Alternatives: paste `database/postgres/01_schema.sql`, `02_routines.sql`, `03_seed.sql` into the
Supabase SQL editor, or run `cd backend && alembic upgrade head`.

**Security:** every table has Row Level Security enabled with no policies, and the stored programs are
revoked from the `anon` / `authenticated` roles, so Supabase's auto-generated REST API can't read
application data. Only the FastAPI backend (connecting as the database owner) can.

## 4. Configure Auth in the dashboard

1. **Authentication → URL Configuration**
   * Site URL: `http://localhost:8000` (your production URL later)
   * Redirect URLs: `http://localhost:8000/auth.html` and `http://127.0.0.1:8000/auth.html`
2. **Authentication → Sign In / Providers → Email**: keep **Confirm email** enabled. Users must click the
   link in the verification e-mail before they can sign in.
3. **Authentication → Emails → Templates**: optionally paste the branded templates from
   `docs/email-templates/` (*Confirm signup* and *Reset password*).
4. **Authentication → Emails → SMTP Settings**: *important for real users.* Supabase's built-in e-mail
   service is meant for testing: it is heavily rate-limited and may only deliver to the e-mail addresses
   of your Supabase organisation's team members. For real users add a custom SMTP provider (for example
   Resend, Brevo, SendGrid, Amazon SES or a Gmail app password).

## 5. Run

```bash
python backend/scripts/run_dev.py      # http://localhost:8000
```

Open `/auth.html` → **Create account**. Supabase e-mails a confirmation link; clicking it opens
`/auth.html?confirmed=1`, signs you in and continues to the app. **Forgot password?** sends a reset link
that opens the "Choose a new password" screen.

## How it works

```
Browser (supabase-js)  ── sign up / sign in / reset ──▶  Supabase Auth  ── e-mails ──▶  user
       │ access token (JWT, auto-refreshed)
       ▼
FastAPI  ── verifies JWT (JWKS or legacy secret; issuer, audience, expiry) ──▶  links/creates users row
       │ SQLAlchemy (psycopg)
       ▼
Supabase PostgreSQL  ── tables (RLS) · PL/pgSQL functions · triggers · views
```
