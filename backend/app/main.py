"""
FastAPI application entry point.

    cd backend
    uvicorn app.main:app --reload --port 8000
    -> open http://localhost:8000  (frontend)  and  http://localhost:8000/docs (API docs)
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect

from app import __version__
from app.api import admin, analysis, applications, auth, billing, optimizer, pro, resumes
from app.core.config import ROOT, settings
from app.core.memory import is_heavy, release
from app.database.session import Base, SessionLocal, engine
from app.ml.registry import get_registry, init_registry
from app.services.llm.providers import get_provider
from app.services.subscription_service import seed_plans

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def ensure_schema() -> None:
    """SQLite (tests/fallback): create tables. PostgreSQL/MySQL: schema comes from database/*.sql or Alembic; just verify."""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
        # create_all never alters existing tables: add nullable columns introduced since the local file was created
        insp = inspect(engine)
        with engine.begin() as conn:
            for table in Base.metadata.sorted_tables:
                have = {c["name"] for c in insp.get_columns(table.name)}
                for col in table.columns:
                    if col.name not in have and col.nullable:
                        conn.exec_driver_sql(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}')
        return
    missing = set(Base.metadata.tables) - set(inspect(engine).get_table_names())
    if missing:
        log.error("Database is missing tables %s. Run `python backend/scripts/setup_database.py` "
                  "(or `alembic upgrade head`).", sorted(missing))
        raise RuntimeError(f"Database schema not installed; missing tables: {sorted(missing)}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    for problem in settings.validate_for_production():
        raise RuntimeError(f"Unsafe production configuration: {problem}")
    # Sync endpoints run in a thread pool; each busy thread can hold a parsed resume and model buffers, so a small
    # pool keeps peak memory bounded on small instances (THREADPOOL_SIZE).
    anyio.to_thread.current_default_thread_limiter().total_tokens = settings.threadpool_size
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    ensure_schema()
    with SessionLocal() as db:
        seed_plans(db)
    t0 = time.time()
    reg = init_registry(settings.models_dir, load_sbert=settings.load_sbert)
    reg.engine()
    st = reg.status()
    log.info("ML artifacts loaded in %.1fs (ready=%s): %s", time.time() - t0, st["ready"],
             ", ".join(f"{a['name']}={'ok' if a['loaded'] else 'MISSING'}" for a in st["artifacts"]))
    log.info("LLM provider: %s | payments: %s | database: %s", get_provider().info(), settings.effective_payment_provider,
             engine.dialect.name)
    release()  # unpickling the models leaves large freed buffers behind; give them back before serving
    yield


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan,
              description="Resume parsing, NLP skill extraction, ML similarity/classification, ATS scoring, "
                          "AI rewriting, application tracking and a Pro career assistant.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])


@app.middleware("http")
async def free_memory_after_heavy_requests(request: Request, call_next):
    resp = await call_next(request)
    if is_heavy(request.method, request.url.path):
        release()
    return resp


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side. Please try again."})


for r in (auth.router, resumes.router, analysis.router, optimizer.router, applications.router, billing.router, pro.router,
          admin.router):
    app.include_router(r)


@app.get("/api/system/health", tags=["system"])
def health():
    reg = get_registry()
    return {"status": "ok", "version": __version__, "models_ready": reg.status()["ready"], "database": engine.dialect.name,
            "llm": get_provider().info(), "payments": settings.effective_payment_provider, "environment": settings.app_env}


@app.get("/api/system/models", tags=["system"])
def models_status():
    reg = get_registry()
    meta = reg.metadata.get("artifacts", {})
    st = reg.status()
    for a in st["artifacts"]:
        m = meta.get(a["name"], {})
        a.update({k: m.get(k) for k in ("algorithm", "metrics", "trained_on", "method", "model", "selected", "weights") if m.get(k) is not None})
    return st


# React single-page app (frontend/, built with `npm run build` into frontend/dist).
# Hashed assets are served from /assets; every other non-API path returns index.html so client-side
# routes such as /dashboard or /analysis/12 work on refresh and from bookmarks.
FRONTEND_DIST = ROOT / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").exists():
    if (FRONTEND_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)  # favicon, robots.txt and other files from frontend/public
        return FileResponse(FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
else:
    log.warning("frontend/dist not found: run `npm install && npm run build` in frontend/ to serve the web app")
