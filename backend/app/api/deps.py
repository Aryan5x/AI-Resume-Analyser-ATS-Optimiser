"""Shared API dependencies: DB session, authenticated user (local JWT or Supabase), admin guard."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_token
from app.core.supabase_auth import get_verifier
from app.database.session import get_db
from app.models import RevokedToken, User

bearer = HTTPBearer(auto_error=False)
EXTERNAL_PASSWORD = "!external"  # never matches a bcrypt hash: Supabase users can't use local login


def _unauthorized(msg: str):
    return HTTPException(status.HTTP_401_UNAUTHORIZED, msg, headers={"WWW-Authenticate": "Bearer"})


def current_token(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """Validated claims plus 'kind' = 'local' | 'supabase'."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise _unauthorized("Not authenticated")
    if settings.effective_auth_provider == "local":
        payload = decode_token(creds.credentials)
        if payload:
            return {**payload, "kind": "local"}
    verifier = get_verifier()
    if verifier:
        claims = verifier.verify(creds.credentials)
        if claims:
            # Supabase sessions are revocable by session_id (stored on logout)
            return {**claims, "kind": "supabase", "jti": claims.get("session_id") or claims.get("jti") or ""}
    raise _unauthorized("Invalid or expired token")


def _supabase_user(db: Session, claims: dict) -> User:
    sid, email = claims["sub"], claims["email"].lower()
    meta = claims.get("user_metadata") or {}
    user = db.scalar(select(User).where(User.supabase_id == sid))
    if user is None:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None and user.supabase_id is None:
            user.supabase_id = sid  # link an existing account with the same (verified) e-mail
        elif user is None:
            user = User(email=email, password_hash=EXTERNAL_PASSWORD, supabase_id=sid,
                        full_name=(meta.get("full_name") or meta.get("name") or "")[:120],
                        is_admin=email in settings.admin_list)
            db.add(user)
    user.email_verified = bool(meta.get("email_verified", True))
    try:
        db.commit()
    except IntegrityError:  # two first requests racing to create the same user
        db.rollback()
        user = db.scalar(select(User).where(User.supabase_id == sid))
    return user


def current_user(payload: dict = Depends(current_token), db: Session = Depends(get_db)) -> User:
    if payload.get("jti") and db.get(RevokedToken, payload["jti"]) is not None:
        raise _unauthorized("Session has been logged out")
    if payload["kind"] == "supabase":
        user = _supabase_user(db, payload)
    else:
        user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise _unauthorized("User not found or inactive")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


def utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
