"""Generate the SQL DDL for the application tables from the SQLAlchemy models.

    python backend/scripts/export_schema.py            # writes both files below
      database/postgres/01_schema.sql   (PostgreSQL / Supabase, with Row Level Security enabled)
      database/mysql/02_schema.sql      (MySQL alternative)
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
warnings.filterwarnings("ignore", message="Cannot correctly sort tables")

from sqlalchemy.dialects import mysql, postgresql  # noqa: E402
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable  # noqa: E402

import app.models  # noqa: E402,F401  (registers tables)
from app.database.session import Base  # noqa: E402

PG_HEADER = """-- =====================================================================
-- AI Resume Analyzer & ATS Optimizer - PostgreSQL schema (Supabase)
-- Generated from backend/app/models by backend/scripts/export_schema.py.
--
-- Run in the Supabase SQL editor, with psql, or with:
--     python backend/scripts/setup_database.py
--
-- Row Level Security is ENABLED on every table with no policies: Supabase's public
-- REST API (anon / authenticated keys) can't read or write these tables. The FastAPI
-- backend connects as the database owner, which bypasses RLS.
-- =====================================================================
"""
MY_HEADER = """-- =====================================================================
-- AI Resume Analyzer & ATS Optimizer - MySQL schema (alternative to PostgreSQL)
-- Generated from backend/app/models by backend/scripts/export_schema.py.
--     mysql -u resume_app -p resume_analyzer < database/mysql/02_schema.sql
-- =====================================================================
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
"""


def ddl(dialect, suffix: str = "") -> list[str]:
    out = []
    for t in Base.metadata.sorted_tables:
        out.append(str(CreateTable(t).compile(dialect=dialect)).strip() + suffix + ";\n")
        for idx in sorted(t.indexes, key=lambda i: i.name):
            out.append(str(CreateIndex(idx).compile(dialect=dialect)).strip() + ";")
        out.append("")
    for t in Base.metadata.sorted_tables:  # deferred (circular) foreign keys
        for fk in t.foreign_key_constraints:
            if fk.use_alter:
                out.append(str(AddConstraint(fk).compile(dialect=dialect)).strip() + ";")
    out.append("")
    return out


def main():
    tables = Base.metadata.sorted_tables
    pg = [PG_HEADER, "BEGIN;", ""]
    pg += [f'DROP TABLE IF EXISTS "{t.name}" CASCADE;' for t in reversed(tables)] + [""]
    pg += ddl(postgresql.dialect())
    pg += ["-- Lock the tables away from Supabase's auto-generated REST API (see header)."]
    pg += [f'ALTER TABLE "{t.name}" ENABLE ROW LEVEL SECURITY;' for t in tables]
    pg += ["", "COMMIT;", ""]
    (ROOT / "database" / "postgres" / "01_schema.sql").write_text("\n".join(pg), encoding="utf-8")

    my = [MY_HEADER] + [f"DROP TABLE IF EXISTS `{t.name}`;" for t in reversed(tables)] + [""]
    my += ddl(mysql.dialect(), " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci")
    my += ["SET FOREIGN_KEY_CHECKS = 1;", ""]
    (ROOT / "database" / "mysql" / "02_schema.sql").write_text("\n".join(my), encoding="utf-8")
    print(f"wrote database/postgres/01_schema.sql and database/mysql/02_schema.sql ({len(tables)} tables)")


if __name__ == "__main__":
    main()
