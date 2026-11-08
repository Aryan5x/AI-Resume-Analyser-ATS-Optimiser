"""Pro career assistant endpoints. Every route checks the subscription entitlement server-side."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.ml.features import structure_report
from app.ml.registry import get_registry
from app.models import CareerReport, RoadmapItem, SavedProject, User
from app.nlp.resume_parser import parse_resume
from app.schemas import ProjectStatusIn, ProRequestIn, RoadmapItemUpdateIn, SaveProjectIn
from app.services import pro_service as pro
from app.services import resume_service as rs
from app.services import subscription_service as subs
from app.services.resume_service import clean_json
from app.services.rewriter import optimize_sections

router = APIRouter(prefix="/api/pro", tags=["pro"])


def _ctx(db: Session, user: User, body: ProRequestIn, feature: str):
    subs.require_feature(db, user, feature)
    resume = rs.get_owned(db, user, body.resume_id)
    prep = pro.prepare(resume.parsed, body.target_role, body.target_company, body.job_description,
                       body.experience_level or user.experience_level)
    if not prep["reqs"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "No requirements found for this role. Paste a job description or choose a role from the list.")
    return resume, prep


def _save(db: Session, user: User, resume, body: ProRequestIn, kind: str, result: dict) -> CareerReport:
    rep = CareerReport(user_id=user.id, resume_id=resume.id, kind=kind, target_company=body.target_company,
                       target_role=body.target_role, input=body.model_dump(exclude={"job_description"}) | {"has_jd": bool(body.job_description)},
                       result=clean_json(result))
    db.add(rep)
    db.flush()
    return rep


@router.get("/meta")
def meta(_: User = Depends(current_user)):
    return pro.meta_options()


@router.post("/project-recommendations")
def project_recommendations(body: ProRequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume, p = _ctx(db, user, body, "project_recommendations")
    projects = pro.recommend_projects(p["prof"], p["reqs"], p["family"], top_n=5)
    custom, llm = pro.custom_projects(p["prof"], p["reqs"], body.target_role, body.target_company)
    result = {"projects": projects, "ai_projects": custom, "llm": llm, "profile": pro.serialize_profile(p["prof"]),
              "requirements": p["reqs"][:30], "provenance": pro.provenance(p["ctx"], p["jd"])}
    rep = _save(db, user, resume, body, "project_recommendations", result)
    db.commit()
    return {"report_id": rep.id, **rep.result}


@router.post("/career-gap-analysis")
def career_gap(body: ProRequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume, p = _ctx(db, user, body, "career_gap_analysis")
    struct = structure_report(parse_resume(resume.raw_text), resume.raw_text)
    gap = pro.career_gap(resume.parsed, p["reqs"], p["prof"], p["jd"], struct)
    result = {"gap": gap, "profile": pro.serialize_profile(p["prof"]), "provenance": pro.provenance(p["ctx"], p["jd"])}
    rep = _save(db, user, resume, body, "career_gap", result)
    db.commit()
    return {"report_id": rep.id, **rep.result}


@router.post("/skill-roadmap")
def skill_roadmap(body: ProRequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """'Build My Profile for My Dream Company': prioritised roadmap with progress tracking."""
    resume, p = _ctx(db, user, body, "skill_roadmap")
    struct = structure_report(parse_resume(resume.raw_text), resume.raw_text)
    gap = pro.career_gap(resume.parsed, p["reqs"], p["prof"], p["jd"], struct)
    projects = pro.recommend_projects(p["prof"], p["reqs"], p["family"], top_n=3)
    items = pro.build_roadmap(p["prof"], p["reqs"], gap, projects, p["family"], p["jd"])
    result = {"coverage": gap["overall_coverage"], "categories": gap["categories"], "projects": projects,
              "provenance": pro.provenance(p["ctx"], p["jd"])}
    rep = _save(db, user, resume, body, "roadmap", result)
    for it in items:
        db.add(RoadmapItem(user_id=user.id, report_id=rep.id, title=it["title"][:250], category=it["category"],
                           priority=it["priority"], reason=it["reason"], evidence=it.get("evidence"), position=it["position"]))
    db.commit()
    return {"report_id": rep.id, **rep.result, "items": _items(db, user, rep.id)}


@router.post("/company-optimization")
def company_optimization(body: ProRequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume, p = _ctx(db, user, body, "company_optimization")
    have = p["prof"]["skills"]
    struct = structure_report(parse_resume(resume.raw_text), resume.raw_text)
    gap = pro.career_gap(resume.parsed, p["reqs"], p["prof"], p["jd"], struct)
    actual = [r for r in p["reqs"] if r["actual"]]
    market = [r for r in p["reqs"] if not r["actual"]]
    edits = optimize_sections(resume.parsed, resume.raw_text, p["jd"], body.target_role, p["ctx"]["company"], get_registry().engine())
    from app.services.pro_service import kb, role_family
    result = {
        "company": p["ctx"]["company"], "role": body.target_role,
        "actual_requirements": [{**r, "present": r["name"] in have} for r in actual],
        "market_signals": [{**r, "present": r["name"] in have} for r in market[:25]],
        "skills_present": [r["name"] for r in p["reqs"] if r["name"] in have],
        "skills_missing": [r["name"] for r in p["reqs"] if r["name"] not in have][:25],
        "qualification_gaps": gap["education_gap"], "experience_gap": gap["experience_gap"],
        "project_requirements": gap["project_gaps"],
        "competencies": {"from_job_description": (p["jd"] or {}).get("soft_skills", []),
                         "interview_focus": kb()["interview_topics"].get(role_family(body.target_role), [])},
        "coverage": gap["overall_coverage"], "resume_edits": edits, "provenance": pro.provenance(p["ctx"], p["jd"]),
    }
    rep = _save(db, user, resume, body, "company_optimization", result)
    db.commit()
    return {"report_id": rep.id, **rep.result}


@router.post("/resume-optimization")
def resume_optimization(body: ProRequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    subs.require_feature(db, user, "advanced_resume_editing")
    resume = rs.get_owned(db, user, body.resume_id)
    jd = pro.parse_job_description(body.job_description, vectorizer=get_registry().tfidf).to_dict() if body.job_description else None
    edits = optimize_sections(resume.parsed, resume.raw_text, jd, body.target_role, body.target_company, get_registry().engine())
    from app.services.export_service import doc_from_parsed
    result = {"edits": edits, "document": doc_from_parsed(resume.parsed)}
    rep = _save(db, user, resume, body, "resume_optimization", result)
    db.commit()
    return {"report_id": rep.id, **rep.result}


# ----------------------------------------------------------------- reports, roadmap progress, saved projects
@router.get("/reports")
def reports(kind: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(CareerReport).where(CareerReport.user_id == user.id)
    if kind:
        q = q.where(CareerReport.kind == kind)
    return [{"id": r.id, "kind": r.kind, "target_role": r.target_role, "target_company": r.target_company, "created_at": r.created_at}
            for r in db.scalars(q.order_by(CareerReport.created_at.desc()).limit(50))]


@router.get("/reports/{report_id}")
def report(report_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.scalar(select(CareerReport).where(CareerReport.id == report_id, CareerReport.user_id == user.id))
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found.")
    out = {"report_id": r.id, "kind": r.kind, "target_role": r.target_role, "target_company": r.target_company,
           "created_at": r.created_at, **r.result}
    if r.kind == "roadmap":
        out["items"] = _items(db, user, r.id)
    return out


def _items(db: Session, user: User, report_id: int) -> list[dict]:
    rows = db.scalars(select(RoadmapItem).where(RoadmapItem.report_id == report_id, RoadmapItem.user_id == user.id).order_by(RoadmapItem.position))
    return [{"id": i.id, "title": i.title, "category": i.category, "priority": i.priority, "reason": i.reason,
             "evidence": i.evidence, "status": i.status} for i in rows]


@router.patch("/roadmap-items/{item_id}")
def update_item(item_id: int, body: RoadmapItemUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    subs.require_feature(db, user, "skill_roadmap")
    i = db.scalar(select(RoadmapItem).where(RoadmapItem.id == item_id, RoadmapItem.user_id == user.id))
    if i is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Roadmap item not found.")
    i.status = body.status
    db.commit()
    items = _items(db, user, i.report_id)
    done = sum(1 for x in items if x["status"] == "done")
    return {"item": next(x for x in items if x["id"] == i.id), "progress": {"done": done, "total": len(items)}}


@router.get("/saved-projects")
def saved_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": p.id, "title": p.title, "data": p.data, "status": p.status, "created_at": p.created_at}
            for p in db.scalars(select(SavedProject).where(SavedProject.user_id == user.id).order_by(SavedProject.created_at.desc()))]


@router.post("/saved-projects", status_code=status.HTTP_201_CREATED)
def save_project(body: SaveProjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    subs.require_feature(db, user, "project_recommendations")
    p = SavedProject(user_id=user.id, title=body.title, data=clean_json(body.data))
    db.add(p)
    db.commit()
    return {"id": p.id, "title": p.title, "status": p.status}


@router.patch("/saved-projects/{pid}")
def project_status(pid: int, body: ProjectStatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(SavedProject).where(SavedProject.id == pid, SavedProject.user_id == user.id))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found.")
    p.status = body.status
    db.commit()
    return {"id": p.id, "status": p.status}


@router.delete("/saved-projects/{pid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(SavedProject).where(SavedProject.id == pid, SavedProject.user_id == user.id))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found.")
    db.delete(p)
    db.commit()
