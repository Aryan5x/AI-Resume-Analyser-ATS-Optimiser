"""Supabase Auth: token verification, user provisioning/linking, local login disabled, bad tokens rejected."""
from __future__ import annotations

import time
import uuid

import jwt
import pytest

URL = "https://example-project.supabase.co"
SECRET = "super-secret-jwt-token-with-at-least-32-characters-long"


def token(sub=None, email="sb.user@example.com", secret=SECRET, iss=f"{URL}/auth/v1", aud="authenticated",
          role="authenticated", exp_in=3600, **extra):
    now = int(time.time())
    claims = {"sub": sub or str(uuid.uuid4()), "email": email, "aud": aud, "iss": iss, "role": role, "iat": now,
              "exp": now + exp_in, "session_id": str(uuid.uuid4()),
              "user_metadata": {"full_name": "Supa Base", "email_verified": True}, **extra}
    return jwt.encode(claims, secret, algorithm="HS256")


@pytest.fixture()
def supabase_mode(client):
    from app.core import supabase_auth
    from app.core.config import settings
    old = (settings.auth_provider, settings.supabase_url, settings.supabase_anon_key, settings.supabase_jwt_secret)
    settings.auth_provider, settings.supabase_url, settings.supabase_anon_key, settings.supabase_jwt_secret = \
        "supabase", URL, "public-anon-key", SECRET
    supabase_auth.get_verifier.cache_clear()
    yield
    settings.auth_provider, settings.supabase_url, settings.supabase_anon_key, settings.supabase_jwt_secret = old
    supabase_auth.get_verifier.cache_clear()


def test_public_auth_config(client, supabase_mode):
    cfg = client.get("/api/auth/config").json()
    assert cfg == {"provider": "supabase", "supabase_url": URL, "supabase_anon_key": "public-anon-key"}


def test_supabase_token_provisions_user_once(client, supabase_mode):
    sub = str(uuid.uuid4())
    h = {"Authorization": f"Bearer {token(sub=sub, email='First.User@example.com')}"}
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == "first.user@example.com" and me["auth"] == "supabase" and me["full_name"] == "Supa Base"
    again = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token(sub=sub, email='first.user@example.com')}"}).json()
    assert again["id"] == me["id"]
    assert client.get("/api/resumes", headers=h).status_code == 200


@pytest.mark.parametrize("bad", [
    dict(secret="wrong-secret-wrong-secret-wrong-secret-123"),
    dict(iss="https://evil.supabase.co/auth/v1"),
    dict(aud="anon"),
    dict(role="anon"),
    dict(exp_in=-3600),
])
def test_invalid_supabase_tokens_rejected(client, supabase_mode, bad):
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token(**bad)}"}).status_code == 401


def test_local_login_disabled_and_logout_revokes_session(client, supabase_mode):
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "Passw0rd!"}).status_code == 400
    h = {"Authorization": f"Bearer {token()}"}
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401
    # a local (non-Supabase) token is not accepted in Supabase mode
    from app.core.security import create_access_token
    local, _, _ = create_access_token(1)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {local}"}).status_code == 401


def test_supabase_user_cannot_use_local_password_change(client, supabase_mode):
    h = {"Authorization": f"Bearer {token()}"}
    r = client.post("/api/auth/change-password", headers=h, json={"current_password": "x", "new_password": "Newpass123"})
    assert r.status_code == 400
