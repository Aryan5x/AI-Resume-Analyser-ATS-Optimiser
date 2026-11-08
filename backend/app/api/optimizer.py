"""Resume optimizer: AI bullet rewriting, resume versions (save / edit / compare / download)."""
from __future__ import annotations

import difflib

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.ml.registry import get_registry
from app.models import ResumeAnalysis, ResumeVersion, User
from app.schemas import CompareIn, RewriteIn, SaveVersionIn, VersionOut, VersionUpdateIn
from app.services import analysis_service as asvc
from app.services import resume_service as rs
from app.services import subscription_service as subs
from app.services.export_service import doc_from_parsed, doc_to_text, render_docx, render_pdf
from app.services.rewriter import rewrite_bullet

router = APIRouter(prefix="/api/optimizer", tags=["optimizer"])


@router.post("/rewrite")
def rewrite(body: RewriteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume = rs.get_owned(db, user, body.resume_id)
    subs.consume_quota(db, user, "ai_rewrites_per_month")
    jd_skills, jd_kw, jd_text = [], [], body.job_description
    if body.analysis_id:
        a = asvc.get_owned(db, user, body.analysis_id)
        jd_skills = a.result["skills"]["required"]["matched"] + a.result["skills"]["required"]["missing"] + \
            a.result["skills"]["preferred"]["matched"] + a.result["skills"]["preferred"]["missing"]
        jd_kw = a.result["keywords"]["found"] + a.result["keywords"]["missing"]
    elif jd_text:
        parsed = asvc.analyze_jd(jd_text)
        jd_skills = [s["name"] for s in parsed["required_skills"] + parsed["preferred_skills"]]
        jd_kw = [k["term"] for k in parsed["keywords"]]
    out = rewrite_bullet(body.bullet, resume.raw_text, jd_text, jd_skills, jd_kw, body.target_role, engine=get_registry().engine())
    db.commit()
    return out


# ----------------------------------------------------------------- versions
def _owned_version(db: Session, user: User, vid: int) -> ResumeVersion:
    v = db.scalar(select(ResumeVersion).where(ResumeVersion.id == vid, ResumeVersion.user_id == user.id))
    if v is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume version not found.")
    return v


@router.get("/template/{resume_id}")
def version_template(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Editable structured document built from the parsed resume (starting point for a new version)."""
    return doc_from_parsed(rs.get_owned(db, user, resume_id).parsed)


@router.post("/save-version", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
def save_version(body: SaveVersionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resume = rs.get_owned(db, user, body.resume_id)
    n = db.scalar(select(func.count()).select_from(ResumeVersion).where(ResumeVersion.user_id == user.id)) or 0
    subs.check_cap(db, user, "resume_versions", n)
    if body.analysis_id:
        asvc.get_owned(db, user, body.analysis_id)
    content = body.content or doc_from_parsed(resume.parsed)
    v = ResumeVersion(user_id=user.id, resume_id=resume.id, name=body.name.strip(), target_company=body.target_company,
                      target_role=body.target_role, content=content, text=doc_to_text(content), source=body.source,
                      analysis_id=body.analysis_id)
    db.add(v)
    db.commit()
    return v


@router.get("/versions", response_model=list[VersionOut])
def list_versions(resume_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(ResumeVersion).where(ResumeVersion.user_id == user.id)
    if resume_id:
        q = q.where(ResumeVersion.resume_id == resume_id)
    return list(db.scalars(q.order_by(ResumeVersion.updated_at.desc())))


@router.get("/versions/{vid}")
def get_version(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _owned_version(db, user, vid)
    analyses = db.scalars(select(ResumeAnalysis).where(ResumeAnalysis.version_id == v.id).order_by(ResumeAnalysis.created_at.desc()).limit(10))
    return {**VersionOut.model_validate(v).model_dump(), "content": v.content, "text": v.text,
            "analyses": [{"id": a.id, "ats_score": a.ats_score, "rating": a.rating, "created_at": a.created_at,
                          "job_title": a.result.get("job", {}).get("title")} for a in analyses]}


@router.put("/versions/{vid}", response_model=VersionOut)
def update_version(vid: int, body: VersionUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _owned_version(db, user, vid)
    data = body.model_dump(exclude_unset=True)
    if "content" in data and data["content"] is not None:
        v.content = data.pop("content")
        v.text = doc_to_text(v.content)
    for k, val in data.items():
        setattr(v, k, val)
    db.commit()
    return v


@router.delete("/versions/{vid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_version(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned_version(db, user, vid))
    db.commit()


@router.get("/versions/{vid}/download")
def download_version(vid: int, format: str = "pdf", user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _owned_version(db, user, vid)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in v.name)[:60] or "resume"
    if format == "docx":
        subs.require_feature(db, user, "docx_export")
        return Response(render_docx(v.content), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="{safe}.docx"'})
    if format == "txt":
        return Response(v.text, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{safe}.txt"'})
    return Response(render_pdf(v.content), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{safe}.pdf"'})


@router.post("/versions/compare")
def compare_versions(body: CompareIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a, b = _owned_version(db, user, body.version_a), _owned_version(db, user, body.version_b)
    diff = []
    for op in difflib.ndiff(a.text.splitlines(), b.text.splitlines()):
        if op[:1] in "+-":
            diff.append({"type": "added" if op[0] == "+" else "removed", "line": op[2:]})
    from app.nlp.skills import get_skill_extractor
    ex = get_skill_extractor()
    sa, sb = ex.extract_names(a.text), ex.extract_names(b.text)
    out = {"a": {"id": a.id, "name": a.name, "last_ats_score": a.last_ats_score, "words": len(a.text.split())},
           "b": {"id": b.id, "name": b.name, "last_ats_score": b.last_ats_score, "words": len(b.text.split())},
           "skills_only_in_a": sorted(sa - sb), "skills_only_in_b": sorted(sb - sa), "diff": diff[:400],
           "similarity": round(difflib.SequenceMatcher(None, a.text, b.text).ratio(), 3)}
    if body.job_description:
        from app.ml.ats import ATSScorer
        from app.ml.features import compute_match_features
        reg = get_registry()
        scorer = ATSScorer(reg.ats_config)
        for key, v in (("a", a), ("b", b)):
            out[key]["ats_for_job"] = scorer.score(compute_match_features(v.text, body.job_description, reg.engine(), reg.tfidf))["overall"]
    return rs.clean_json(out)
