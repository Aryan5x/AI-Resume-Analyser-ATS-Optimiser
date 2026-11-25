"""Account-level operations shared by the user's own settings page and the admin panel."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.supabase_auth import get_verifier
from app.models import Resume, User


def delete_user(db: Session, user: User) -> bool:
    """Delete the account, its resume files and every related row. Returns whether the Supabase auth user was removed
    too (only possible with SUPABASE_SERVICE_ROLE_KEY; otherwise the auth user remains and a new empty account would be
    created if they sign in again)."""
    for r in db.scalars(select(Resume).where(Resume.user_id == user.id)):
        Path(r.file_path).unlink(missing_ok=True)
    removed_auth = False
    if user.supabase_id and (v := get_verifier()):
        removed_auth = v.delete_user(user.supabase_id)
    db.delete(user)
    db.commit()
    return removed_auth
