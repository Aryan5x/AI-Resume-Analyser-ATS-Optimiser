"""Start the dev server.  python backend/scripts/run_dev.py [--sqlite] [--port 8000] [--no-build]

Builds the React frontend first when frontend/dist is missing or older than frontend/src (needs Node.js).
--sqlite uses database/dev.db and the built-in login instead of DATABASE_URL + Supabase (offline demo;
stored procedures are then replaced by their ORM equivalents).
For live frontend editing run `npm run dev` in frontend/ as well and open http://localhost:5173.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONT = ROOT / "frontend"


def _newest(path: Path) -> float:
    return max((p.stat().st_mtime for p in path.rglob("*") if p.is_file()), default=0.0)


def build_frontend() -> None:
    dist = FRONT / "dist" / "index.html"
    sources = [FRONT / "src", FRONT / "index.html", FRONT / "package.json"]
    newest_src = max(_newest(p) if p.is_dir() else p.stat().st_mtime for p in sources if p.exists())
    if dist.exists() and dist.stat().st_mtime >= newest_src:
        return
    npm = shutil.which("npm")
    if not npm:
        print("frontend/dist is missing or stale and Node.js is not installed: install Node 20+ and run `npm install && npm run build` in frontend/")
        return
    if not (FRONT / "node_modules").exists():
        print("Installing frontend dependencies (npm ci)…")
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONT, check=True)
    print("Building the frontend (vite build)…")
    subprocess.run([npm, "run", "build"], cwd=FRONT, check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sqlite", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-build", action="store_true", help="skip the automatic frontend build")
    a = ap.parse_args()
    if not a.no_build:
        build_frontend()
    if a.sqlite:
        # offline demo: local SQLite file + built-in login, never touches Supabase
        os.environ["DATABASE_URL"] = f"sqlite:///{(ROOT / 'database' / 'dev.db').as_posix()}"
        os.environ["AUTH_PROVIDER"] = "local"
    sys.path.insert(0, str(ROOT / "backend"))
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=a.port, app_dir=str(ROOT / "backend"))
