"""Start the dev server.  python backend/scripts/run_dev.py [--sqlite] [--port 8000]

--sqlite uses database/dev.db and the built-in login instead of DATABASE_URL + Supabase (offline demo;
stored procedures are then replaced by their ORM equivalents).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sqlite", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if a.sqlite:
        # offline demo: local SQLite file + built-in login, never touches Supabase
        os.environ["DATABASE_URL"] = f"sqlite:///{(ROOT / 'database' / 'dev.db').as_posix()}"
        os.environ["AUTH_PROVIDER"] = "local"
    sys.path.insert(0, str(ROOT / "backend"))
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=a.port, app_dir=str(ROOT / "backend"))
