"""Run the project's SQL scripts (database/postgres/*.sql or database/mysql/*.sql) through SQLAlchemy."""
from __future__ import annotations

import re
from pathlib import Path

DB_DIR = Path(__file__).resolve().parents[3] / "database"
PG_DIR = DB_DIR / "postgres"
MYSQL_DIR = DB_DIR / "mysql"

# files executed in order by `setup_database.py` / Alembic for each dialect
SCRIPTS = {
    "postgresql": {"schema": PG_DIR / "01_schema.sql", "routines": PG_DIR / "02_routines.sql", "seed": PG_DIR / "03_seed.sql",
                   "cron": PG_DIR / "04_cron.sql"},
    "mysql": {"schema": MYSQL_DIR / "02_schema.sql", "routines": MYSQL_DIR / "03_routines.sql", "seed": MYSQL_DIR / "04_seed.sql"},
}


def split_mysql_script(sql: str) -> list[str]:
    """Split a MySQL client script (with DELIMITER blocks) into executable statements."""
    statements, buf, delim = [], [], ";"
    for line in sql.splitlines():
        stripped = line.strip()
        m = re.match(r"^DELIMITER\s+(\S+)\s*$", stripped, re.I)
        if m:
            delim = m.group(1)
            continue
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        buf.append(line)
        if stripped.endswith(delim):
            stmt = "\n".join(buf).rstrip()
            stmt = stmt[: -len(delim)].strip()
            if stmt and not re.match(r"^(USE|SOURCE)\b", stmt, re.I):
                statements.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def run_script(connection, path: Path) -> int:
    """Execute a .sql file on a SQLAlchemy connection. PostgreSQL files run as one batch (dollar-quoted
    PL/pgSQL bodies contain semicolons); MySQL files are split on their DELIMITER markers."""
    sql = path.read_text(encoding="utf-8")
    if connection.dialect.name == "postgresql":
        # raw cursor without parameters: '%' in PL/pgSQL (RAISE ... %) must not be read as a placeholder
        cur = connection.connection.dbapi_connection.cursor()
        try:
            cur.execute(sql)
        finally:
            cur.close()
        return 1
    n = 0
    for stmt in split_mysql_script(sql):
        if stmt.upper().startswith("SELECT '"):
            continue  # status echo lines meant for the CLI
        connection.exec_driver_sql(stmt)
        n += 1
    return n
