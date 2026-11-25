"""
Supabase Auth integration.

The browser signs users up / in with supabase-js; Supabase sends the confirmation and
password-reset e-mails. Every API request carries the Supabase access token (a JWT),
which is verified here:
  * asymmetric signing keys (ES256/RS256, current Supabase default) via the project's JWKS
    endpoint  <SUPABASE_URL>/auth/v1/.well-known/jwks.json  (keys cached)
  * legacy HS256 projects via SUPABASE_JWT_SECRET
Issuer, audience ("authenticated") and expiry are always checked.
"""
from __future__ import annotations

import logging
from functools import lru_cache

import httpx
import jwt

from app.core.config import settings

log = logging.getLogger("app.auth.supabase")
ALLOWED_ALGS = {"ES256", "RS256", "HS256"}


class SupabaseVerifier:
    def __init__(self, url: str, jwt_secret: str | None, audience: str):
        self.base = url.rstrip("/")
        self.issuer = f"{self.base}/auth/v1"
        self.audience = audience
        self.secret = jwt_secret
        self.jwks = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=600, timeout=10)

    def verify(self, token: str) -> dict | None:
        try:
            alg = jwt.get_unverified_header(token).get("alg")
            if alg not in ALLOWED_ALGS:
                return None
            if alg == "HS256":
                if not self.secret:
                    return None
                key = self.secret
            else:
                key = self.jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=[alg], audience=self.audience, issuer=self.issuer,
                                options={"require": ["exp", "sub", "iss"]}, leeway=30)
        except jwt.PyJWTError as exc:
            log.info("rejected Supabase token: %s", exc.__class__.__name__)
            return None
        if claims.get("role") != "authenticated" or not claims.get("email"):
            return None
        return claims

    def delete_user(self, supabase_id: str) -> bool:
        """Remove the auth user too (needs SUPABASE_SERVICE_ROLE_KEY, server-side only)."""
        key = settings.supabase_service_role_key
        if not key:
            return False
        try:
            r = httpx.delete(f"{self.issuer}/admin/users/{supabase_id}", headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=10)
            return r.status_code in (200, 204, 404)
        except httpx.HTTPError:
            return False

    def set_banned(self, supabase_id: str, banned: bool) -> bool:
        """Ban/unban in Supabase Auth too, so a banned user can't even get a new session (needs the service role key)."""
        key = settings.supabase_service_role_key
        if not key:
            return False
        try:
            r = httpx.put(f"{self.issuer}/admin/users/{supabase_id}", json={"ban_duration": "876000h" if banned else "none"},
                          headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=10)
            return r.status_code == 200
        except httpx.HTTPError:
            return False


@lru_cache(maxsize=1)
def get_verifier() -> SupabaseVerifier | None:
    if settings.effective_auth_provider != "supabase" or not settings.supabase_url:
        return None
    return SupabaseVerifier(settings.supabase_url, settings.supabase_jwt_secret, settings.supabase_jwt_audience)


def public_config() -> dict:
    """What the browser needs to start supabase-js (the anon key is public by design)."""
    if settings.effective_auth_provider == "supabase":
        return {"provider": "supabase", "supabase_url": settings.supabase_url, "supabase_anon_key": settings.supabase_anon_key}
    return {"provider": "local"}
