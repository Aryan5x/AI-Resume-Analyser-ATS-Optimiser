"""Resume upload, listing, details, corrections, download and deletion."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.models import Resume, User
from app.schemas import ResumeDetail, ResumeSummary, ResumeUpdateIn
from app.services import resume_service as rs

router = APIRouter(prefix="/api/resumes", tags=["resumes"])


@router.post("/upload", response_model=ResumeDetail, status_code=status.HTTP_201_CREATED)
async def upload(file: UploadFile = File(...), title: str | None = Form(default=None),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = await file.read()
    return rs.create_resume(db, user, data, file.filename or "resume", title)


@router.get("", response_model=list[ResumeSummary])
def list_resumes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())))


@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return rs.get_owned(db, user, resume_id)


@router.put("/{resume_id}", response_model=ResumeDetail)
def update_resume(resume_id: int, body: ResumeUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = rs.get_owned(db, user, resume_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes:
        r.title = changes.pop("title") or r.title
    return rs.update_parsed(db, r, changes) if changes else (db.commit() or r)


@router.get("/{resume_id}/file")
def download_original(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = rs.get_owned(db, user, resume_id)
    if not Path(r.file_path).exists():
        raise HTTPException(status.HTTP_410_GONE, "The original file is no longer stored.")
    return FileResponse(r.file_path, filename=r.original_filename)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rs.delete_resume(db, rs.get_owned(db, user, resume_id))
