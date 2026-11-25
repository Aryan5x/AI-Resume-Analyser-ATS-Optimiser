"""
Test fixtures. The API runs against a throw-away SQLite database by default, or against
PostgreSQL when TEST_DATABASE_URL is set (a fresh database: tables + PL/pgSQL programs are
installed automatically), with the real model artifacts in models/, the rule-based LLM
provider, local auth (Supabase verification is tested in test_supabase_auth.py) and the
development payment gateway.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="resumeiq-tests-"))
TEST_DB = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{(TMP / 'test.db').as_posix()}"
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": TEST_DB,
    "AUTH_PROVIDER": "local",
    "SUPABASE_URL": "", "SUPABASE_ANON_KEY": "",
    "UPLOAD_DIR": str(TMP / "uploads"),
    "LLM_PROVIDER": "rule_based",
    "PAYMENT_PROVIDER": "razorpay",      # no keys -> dev gateway outside production
    "RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "",
    "SECRET_KEY": "test-secret-key-that-is-long-enough-123456",
    "ADMIN_EMAILS": "admin@example.com",
})
sys.path.insert(0, str(ROOT / "backend"))

SYNTH = ROOT / "ml" / "datasets" / "synthetic" / "resumes"
JD_BACKEND = ("Backend Software Engineer. Requirements: Python, FastAPI or Django, PostgreSQL, REST APIs, Git, Docker. "
              "Build and maintain backend services and databases for our platform. Bachelor's degree in Computer Science. "
              "Nice to have: Redis, Kubernetes, AWS.")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.core.ratelimit import limiter
    from app.main import app
    limiter.enabled = False
    if TEST_DB.startswith("postgresql"):  # fresh PostgreSQL database: tables + PL/pgSQL programs + seed
        from app.database.session import engine
        from app.database.sql_script import SCRIPTS, run_script
        for step in ("schema", "routines", "seed"):
            with engine.begin() as conn:
                run_script(conn, SCRIPTS["postgresql"][step])
    with TestClient(app) as c:
        yield c


def _register(client, email, password="Passw0rd!"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": "Test User"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def make_user(client):
    import uuid

    def _make(email=None):
        return _register(client, email or f"user-{uuid.uuid4().hex[:8]}@example.com")
    return _make


@pytest.fixture()
def admin(client):
    """The admin account (admin@example.com is in ADMIN_EMAILS); created once, then signed in again."""
    r = client.post("/api/auth/register", json={"email": "admin@example.com", "password": "Passw0rd!", "full_name": "Admin"})
    if r.status_code == 409:
        r = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "Passw0rd!"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def user(make_user):
    return make_user()


@pytest.fixture()
def uploaded(client, user):
    with open(SYNTH / "A_improved.pdf", "rb") as f:
        r = client.post("/api/resumes/upload", headers=user, files={"file": ("A_improved.pdf", f, "application/pdf")})
    assert r.status_code == 201, r.text
    return user, r.json()


@pytest.fixture()
def pro_user(client, make_user):
    """A user who bought Pro through the full (dev-gateway) payment flow."""
    h = make_user()
    order = client.post("/api/payments/create-order", headers=h, json={"plan_code": "pro_monthly"}).json()
    signed = client.post("/api/payments/dev/simulate", headers=h, json={"order_id": order["order_id"]}).json()
    r = client.post("/api/payments/verify", headers=h, json=signed)
    assert r.status_code == 200, r.text
    return h
