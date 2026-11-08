"""
Resume <-> job analysis orchestration.

Pipeline: parse resume -> parse JD -> shared features (similarity, skills,
keywords, experience, education, structure) -> ATS score (configured weights)
-> domain classifier -> [Pro] fit classifier + requirement-level evidence ->
deterministic suggestions. Everything is computed from the loaded artifacts;
there are no canned results.
"""
from __future__ import annotations

import time

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml.ats import ATSScorer
from app.ml.features import best_evidence, compute_match_features
from app.ml.predict import predict_domain, predict_fit
from app.ml.registry import get_registry
from app.models import JobDescription, Resume, ResumeAnalysis, ResumeVersion, User
from app.nlp.jd_parser import parse_job_description
from app.nlp.resume_parser import parse_resume
from app.services import subscription_service as subs
from app.services.resume_service import clean_json
from app.services.suggestions import build_suggestions


def analyze_jd(jd_text: str) -> dict:
    reg = get_registry()
    jd = parse_job_description(jd_text, vectorizer=reg.tfidf)
    return clean_json(jd.to_dict())


def _resume_for(resume: Resume, text: str, use_corrections: bool):
    parsed = parse_resume(text)
    if use_corrections and resume.user_corrected and resume.parsed.get("skills") is not None:
        parsed.skills = resume.parsed["skills"]  # user-corrected skills take precedence
    return parsed


def run_analysis(db: Session, user: User, resume: Resume, jd_text: str, jd_title: str | None = None,
                 company: str | None = None, version: ResumeVersion | None = None, count_quota: bool = True) -> ResumeAnalysis:
    if len((jd_text or "").split()) < 15:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Please paste a fuller job description (at least ~15 words).")
    if count_quota:
        subs.consume_quota(db, user, "analyses_per_month")
    t0 = time.time()
    reg = get_registry()
    engine = reg.engine()
    text = version.text if version else resume.raw_text
    pr = _resume_for(resume, text, use_corrections=version is None)
    jd = parse_job_description(jd_text, vectorizer=reg.tfidf)
    feats = compute_match_features(text, jd_text, engine, reg.tfidf, parsed_resume=pr, parsed_jd=jd)
    ats = ATSScorer(reg.ats_config).score(feats)
    pro = subs.has_feature(db, user, "advanced_semantic")
    d = feats["_detail"]
    rskills = {s["name"] for s in pr.skills}

    result = {
        "ats": ats,
        "semantic": {"score": round(100 * feats["semantic"], 1), "method": d["similarity"]["method"],
                     "raw": d["similarity"]["raw"] if pro else None},
        "skills": {"required": d["required"], "preferred": d["preferred"],
                   "resume_skills": sorted(rskills), "jd_soft_skills": jd.soft_skills,
                   "resume_soft_skills": sorted(s["name"] for s in pr.skills if s.get("type") == "soft")},
        "keywords": d["keywords"],
        "experience": {**d["experience"], "score": None if feats["experience_score"] != feats["experience_score"] else round(100 * feats["experience_score"], 1)},
        "education": {"message": d["education"], "score": None if feats["education_score"] != feats["education_score"] else round(100 * feats["education_score"], 1),
                      "resume_degree": pr.highest_degree, "required_level": jd.education_level},
        "structure": d["structure"],
        "domain": predict_domain(reg.get("resume_classifier"), text),
        "job": {"title": jd_title or jd.title, "company": company, "min_years": jd.min_years_experience,
                "seniority": jd.seniority, "education_level": jd.education_level,
                "responsibilities": jd.responsibilities[:12], "n_required": len(jd.required_skills),
                "n_preferred": len(jd.preferred_skills)},
        "suggestions": build_suggestions(feats, rskills, pr.bullets),
        "tier": "pro" if pro else "free",
        "locked": [] if pro else ["advanced_semantic"],
    }
    if pro:
        result["fit_prediction"] = predict_fit(reg.get("fit_classifier"), feats)
        result["evidence"] = best_evidence(jd.qualifications + jd.responsibilities, text, engine)
        result["features"] = {k: v for k, v in feats.items() if not k.startswith("_")}
    result["timing_ms"] = round(1000 * (time.time() - t0))

    jdrow = JobDescription(user_id=user.id, title=jd_title or jd.title, company=company, text=jd_text,
                           parsed=clean_json(jd.to_dict()))
    db.add(jdrow)
    db.flush()
    meta = reg.metadata.get("artifacts", {})
    row = ResumeAnalysis(
        user_id=user.id, resume_id=resume.id, version_id=version.id if version else None, job_description_id=jdrow.id,
        ats_score=ats["overall"], rating=ats["rating"], semantic_score=result["semantic"]["score"],
        fit_label=(result.get("fit_prediction") or {}).get("label"), similarity_method=d["similarity"]["method"],
        result=clean_json(result),
        model_versions={k: {"version": v.get("version"), "sha256": (v.get("sha256") or "")[:12]} for k, v in meta.items()},
    )
    db.add(row)
    if version:
        version.last_ats_score = ats["overall"]
    db.commit()
    db.refresh(row)
    return row


def history_query(db: Session, user: User):
    return select(ResumeAnalysis).where(ResumeAnalysis.user_id == user.id).order_by(ResumeAnalysis.created_at.desc())


def visible_history(db: Session, user: User, limit: int = 50) -> tuple[list[ResumeAnalysis], int]:
    cap = subs.limit_for(db, user, "history_visible")
    total = db.scalar(select(func.count()).select_from(ResumeAnalysis).where(ResumeAnalysis.user_id == user.id)) or 0
    n = limit if cap is None else min(limit, int(cap))
    return list(db.scalars(history_query(db, user).limit(n))), total


def get_owned(db: Session, user: User, analysis_id: int) -> ResumeAnalysis:
    a = db.scalar(select(ResumeAnalysis).where(ResumeAnalysis.id == analysis_id, ResumeAnalysis.user_id == user.id))
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found.")
    return a
