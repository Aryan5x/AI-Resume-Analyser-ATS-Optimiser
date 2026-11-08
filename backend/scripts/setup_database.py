"""Create the tables, PL/pgSQL (or MySQL) stored programs and seed data in the database from DATABASE_URL.

    python backend/scripts/setup_database.py              # schema + routines + seed
    python backend/scripts/setup_database.py --cron       # also schedule pg_cron maintenance (Supabase)
    python backend/scripts/setup_database.py --routines   # (re)install stored programs only

WARNING: the schema step DROPs and recreates the application tables (fresh install only).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.database.sql_script import SCRIPTS, run_script  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--routines", action="store_true", help="only (re)install stored programs")
    ap.add_argument("--cron", action="store_true", help="also install the pg_cron schedule (PostgreSQL)")
    ap.add_argument("--yes", action="store_true", help="don't ask before dropping existing tables")
    a = ap.parse_args()
    eng = create_engine(settings.database_url)
    dialect = eng.dialect.name
    if dialect not in SCRIPTS:
        sys.exit(f"DATABASE_URL points to '{dialect}'. Set it to your Supabase/PostgreSQL (or MySQL) database first.")
    steps = ["routines"] if a.routines else ["schema", "routines", "seed"]
    if a.cron and dialect == "postgresql":
        steps.append("cron")
    with eng.connect() as c:
        existing = c.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_name = 'users'")).scalar()
    if "schema" in steps and existing and not a.yes:
        if input("Tables already exist and will be DROPPED and recreated. Type 'yes' to continue: ").strip().lower() != "yes":
            sys.exit("Aborted.")
    for step in steps:
        with eng.begin() as c:
            run_script(c, SCRIPTS[dialect][step])
        print(f"  ok  {step:9s} {SCRIPTS[dialect][step].relative_to(ROOT)}")
    with eng.connect() as c:
        if dialect == "postgresql":
            n = c.execute(text("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                               "WHERE n.nspname = 'public' AND (p.proname LIKE 'sp\\_%' OR p.proname LIKE 'fn\\_%')")).scalar()
        else:
            n = c.execute(text("SELECT count(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE()")).scalar()
    print(f"Done: {dialect} database ready ({n} stored functions/procedures).")


if __name__ == "__main__":
    main()
