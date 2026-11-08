"""Application tracker: CRUD, notes, interviews, status history; dashboard analytics."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database import procedures as procs
from app.database.session import get_db
from app.models import (Application, ApplicationNote, ApplicationStatusHistory, Interview, ResumeAnalysis, ResumeVersion,
                        User)
from app.schemas import ApplicationIn, ApplicationUpdateIn, InterviewIn, NoteIn
from app.services import subscription_service as subs
from app.services.resume_service import clean_json

router = APIRouter(tags=["applications"])


def _owned(db: Session, user: User, app_id: int) -> Application:
    a = db.scalar(select(Application).where(Application.id == app_id, Application.user_id == user.id))
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found.")
    return a


def _check_refs(db: Session, user: User, version_id, analysis_id):
    if version_id and not db.scalar(select(ResumeVersion.id).where(ResumeVersion.id == version_id, ResumeVersion.user_id == user.id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume version not found.")
    if analysis_id and not db.scalar(select(ResumeAnalysis.id).where(ResumeAnalysis.id == analysis_id, ResumeAnalysis.user_id == user.id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found.")


def _out(a: Application, db: Session) -> dict:
    version_name = db.scalar(select(ResumeVersion.name).where(ResumeVersion.id == a.resume_version_id)) if a.resume_version_id else None
    return {"id": a.id, "company": a.company, "job_title": a.job_title, "job_url": a.job_url, "location": a.location,
            "application_date": a.application_date, "status": a.status, "resume_version_id": a.resume_version_id,
            "resume_version_name": version_name, "analysis_id": a.analysis_id, "notes_summary": a.notes_summary,
            "created_at": a.created_at, "updated_at": a.updated_at,
            "interviews": [{"id": i.id, "scheduled_at": i.scheduled_at, "round_name": i.round_name, "mode": i.mode,
                            "notes": i.notes, "outcome": i.outcome} for i in a.interviews],
            "notes": [{"id": n.id, "content": n.content, "created_at": n.created_at} for n in a.notes]}


def _history(db: Session, a: Application, old: str | None):
    """With the stored programs installed (PostgreSQL or MySQL) the trigger writes the audit row; else the service does."""
    if not procs.routines(db) and old != a.status:
        db.add(ApplicationStatusHistory(application_id=a.id, old_status=old, new_status=a.status))


@router.post("/api/applications", status_code=status.HTTP_201_CREATED)
def create(body: ApplicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count()).select_from(Application).where(Application.user_id == user.id)) or 0
    subs.check_cap(db, user, "applications_tracked", n)
    _check_refs(db, user, body.resume_version_id, body.analysis_id)
    a = Application(user_id=user.id, **body.model_dump())
    db.add(a)
    db.flush()
    _history(db, a, None)
    db.commit()
    db.refresh(a)
    return _out(a, db)


@router.get("/api/applications")
def list_apps(status_filter: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Application).where(Application.user_id == user.id)
    if status_filter:
        q = q.where(Application.status == status_filter)
    return [_out(a, db) for a in db.scalars(q.order_by(Application.updated_at.desc()))]


@router.get("/api/applications/{app_id}")
def get_app(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    hist = db.scalars(select(ApplicationStatusHistory).where(ApplicationStatusHistory.application_id == a.id)
                      .order_by(ApplicationStatusHistory.changed_at))
    return {**_out(a, db), "status_history": [{"old": h.old_status, "new": h.new_status, "at": h.changed_at} for h in hist]}


@router.put("/api/applications/{app_id}")
def update_app(app_id: int, body: ApplicationUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    data = body.model_dump(exclude_unset=True)
    _check_refs(db, user, data.get("resume_version_id"), None)
    old = a.status
    for k, v in data.items():
        setattr(a, k, v)
    if a.status == "applied" and a.application_date is None:
        a.application_date = datetime.now(timezone.utc).date()
    _history(db, a, old)
    db.commit()
    db.refresh(a)
    return _out(a, db)


@router.delete("/api/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_app(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, user, app_id))
    db.commit()


@router.post("/api/applications/{app_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(app_id: int, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    db.add(ApplicationNote(application_id=a.id, content=body.content.strip()))
    db.commit()
    db.refresh(a)
    return _out(a, db)


@router.delete("/api/applications/{app_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(app_id: int, note_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    n = db.scalar(select(ApplicationNote).where(ApplicationNote.id == note_id, ApplicationNote.application_id == a.id))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found.")
    db.delete(n)
    db.commit()


@router.post("/api/applications/{app_id}/interviews", status_code=status.HTTP_201_CREATED)
def add_interview(app_id: int, body: InterviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    db.add(Interview(application_id=a.id, **body.model_dump()))
    if a.status in ("saved", "applied", "assessment"):
        old, a.status = a.status, "interview"
        _history(db, a, old)
    db.commit()
    db.refresh(a)
    return _out(a, db)


@router.delete("/api/applications/{app_id}/interviews/{iid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_interview(app_id: int, iid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, user, app_id)
    i = db.scalar(select(Interview).where(Interview.id == iid, Interview.application_id == a.id))
    if i is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Interview not found.")
    db.delete(i)
    db.commit()


# ----------------------------------------------------------------- dashboard
@router.get("/api/dashboard/analytics")
def analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tier = subs.tier(db, user)
    pro = subs.has_feature(db, user, "advanced_analytics")
    out = {"stats": procs.dashboard_stats(db, user.id, tier), "funnel": procs.application_funnel(db, user.id),
           "trend": procs.score_trend(db, user.id, 20 if pro else 5), "tier": tier,
           "upcoming": [{"application_id": a.id, "company": a.company, "job_title": a.job_title, "scheduled_at": i.scheduled_at,
                         "round_name": i.round_name}
                        for i, a in db.execute(select(Interview, Application).join(Application)
                                               .where(Application.user_id == user.id, Interview.scheduled_at >= datetime.now(timezone.utc))
                                               .order_by(Interview.scheduled_at).limit(5)).all()],
           "source": {"postgresql": "plpgsql_functions", "mysql": "mysql_stored_procedures"}.get(procs.routines(db), "orm")}
    if pro:
        out["top_missing_skills"] = procs.top_missing_skills(db, user.id, 10)
        comps = {}
        rows = db.scalars(select(ResumeAnalysis.result).where(ResumeAnalysis.user_id == user.id).order_by(ResumeAnalysis.created_at.desc()).limit(30))
        for res in rows:
            for b in res.get("ats", {}).get("breakdown", []):
                if b.get("score") is not None:
                    comps.setdefault(b["label"], []).append(b["score"])
        out["component_averages"] = [{"label": k, "average": round(sum(v) / len(v), 1)} for k, v in comps.items()]
    else:
        out["locked"] = ["advanced_analytics"]
    return clean_json(out)
