"""Authentication: register, login, logout (token revocation), profile, password, account deletion."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_token, current_user
from app.core.config import settings
from app.core.ratelimit import limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.core.supabase_auth import get_verifier, public_config
from app.database.session import get_db
from app.models import Resume, RevokedToken, User
from app.schemas import LoginIn, PasswordChangeIn, ProfileIn, RegisterIn, TokenOut, UserOut
from app.services import subscription_service as subs

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _local_only():
    if settings.effective_auth_provider != "local":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sign-up and sign-in are handled by Supabase Auth on this server.")


@router.get("/config")
def auth_config():
    """Public: which auth provider the frontend should use (Supabase URL + anon key are public by design)."""
    return public_config()


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    _local_only()
    limiter.check(request, "register", 10, 3600)
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this e-mail already exists.")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name.strip(),
                is_admin=email in settings.admin_list)
    db.add(user)
    db.commit()
    token, exp, _ = create_access_token(user.id)
    return TokenOut(access_token=token, expires_at=exp)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    _local_only()
    limiter.check(request, "login", 20, 900)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect e-mail or password.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled.")
    token, exp, _ = create_access_token(user.id)
    return TokenOut(access_token=token, expires_at=exp)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: dict = Depends(current_token), db: Session = Depends(get_db)):
    """Local tokens: revoke the JWT id. Supabase: revoke the session id (the browser also calls supabase.auth.signOut())."""
    if payload.get("jti") and db.get(RevokedToken, payload["jti"]) is None:
        db.add(RevokedToken(jti=payload["jti"], expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc)))
        db.commit()


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {**UserOut.model_validate(user).model_dump(), "subscription": subs.status_summary(db, user),
            "auth": "supabase" if user.supabase_id else "local"}


@router.put("/me", response_model=UserOut)
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.supabase_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your password is managed by Supabase. Use 'Forgot password' on the sign-in page.")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    db.commit()


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Privacy: delete the account, all resumes (files included) and every related row."""
    for r in db.scalars(select(Resume).where(Resume.user_id == user.id)):
        Path(r.file_path).unlink(missing_ok=True)
    if user.supabase_id and (v := get_verifier()):
        v.delete_user(user.supabase_id)  # only with SUPABASE_SERVICE_ROLE_KEY; otherwise the auth user remains in Supabase
    db.delete(user)
    db.commit()
