"""Job-description analysis and resume <-> job matching."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.models import JobDescription, ResumeAnalysis, ResumeVersion, User
from app.schemas import AnalysisSummary, AnalyzeIn, JDIn
from app.services import analysis_service as svc
from app.services import resume_service as rs
from app.services.resume_service import clean_json

router = APIRouter(tags=["analysis"])


@router.post("/api/jobs/analyze")
def analyze_job(body: JDIn, save: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    parsed = svc.analyze_jd(body.text)
    out = {"parsed": parsed, "id": None}
    if save:
        jd = JobDescription(user_id=user.id, title=body.title or parsed.get("title"), company=body.company, text=body.text, parsed=parsed)
        db.add(jd)
        db.commit()
        out["id"] = jd.id
    return out


@router.get("/api/jobs")
def list_jobs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(JobDescription).where(JobDescription.user_id == user.id).order_by(JobDescription.created_at.desc()).limit(50))
    return [{"id": j.id, "title": j.title, "company": j.company, "created_at": j.created_at,
             "n_required": len(j.parsed.get("required_skills", []))} for j in rows]


@router.get("/api/jobs/{job_id}")
def get_job(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    j = db.scalar(select(JobDescription).where(JobDescription.id == job_id, JobDescription.user_id == user.id))
    if j is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job description not found.")
    return {"id": j.id, "title": j.title, "company": j.company, "text": j.text, "parsed": j.parsed, "created_at": j.created_at}


@router.delete("/api/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    j = db.scalar(select(JobDescription).where(JobDescription.id == job_id, JobDescription.user_id == user.id))
    if j is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job description not found.")
    db.execute(delete(ResumeAnalysis).where(ResumeAnalysis.job_description_id == job_id))
    db.delete(j)
    db.commit()
    return None


@router.post("/api/analysis/analyze", status_code=status.HTTP_201_CREATED)
def analyze(body: AnalyzeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume = rs.get_owned(db, user, body.resume_id)
    version = None
    if body.version_id:
        version = db.scalar(select(ResumeVersion).where(ResumeVersion.id == body.version_id, ResumeVersion.user_id == user.id,
                                                        ResumeVersion.resume_id == resume.id))
        if version is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume version not found.")
    a = svc.run_analysis(db, user, resume, body.job_description, body.job_title, body.company, version)
    return _full(a)


@router.get("/api/analysis/history")
def history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows, total = svc.visible_history(db, user)
    items = []
    for a in rows:
        job = a.result.get("job", {})
        items.append({**AnalysisSummary.model_validate(a).model_dump(), "job_title": job.get("title"), "company": job.get("company")})
    return {"items": items, "total": total, "hidden": max(0, total - len(items))}


@router.get("/api/analysis/{analysis_id}")
def get_analysis(analysis_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _full(svc.get_owned(db, user, analysis_id))


@router.delete("/api/analysis/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(analysis_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(svc.get_owned(db, user, analysis_id))
    db.commit()


def _full(a) -> dict:
    return clean_json({"id": a.id, "resume_id": a.resume_id, "version_id": a.version_id, "job_description_id": a.job_description_id,
                       "ats_score": a.ats_score, "rating": a.rating, "created_at": a.created_at.isoformat(),
                       "model_versions": a.model_versions, **a.result})
