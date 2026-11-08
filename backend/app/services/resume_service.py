"""Resume upload, parsing, storage and user corrections."""
from __future__ import annotations

import math
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml.predict import predict_domain
from app.ml.registry import get_registry
from app.models import ExtractedSkill, Resume, User
from app.nlp.document_parser import DocumentError, extract_text
from app.nlp.resume_parser import parse_resume
from app.nlp.skills import get_skill_extractor


def clean_json(obj):
    """Replace NaN/inf with None and numpy scalars with Python types (JSON columns + responses)."""
    if isinstance(obj, dict):
        return {str(k): clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean_json(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


def _store_file(user_id: int, data: bytes, ext: str) -> Path:
    folder = settings.upload_dir / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)
    return path


def _sync_skills(db: Session, resume: Resume, skills: list[dict], source: str) -> None:
    resume.skills.clear()
    db.flush()
    seen = set()
    for s in skills:
        name = s["name"]
        if name in seen:
            continue
        seen.add(name)
        resume.skills.append(ExtractedSkill(name=name, category=s.get("category_label") or s.get("category") or "Other",
                                            evidence=s.get("evidence", "listed"), confidence=float(s.get("confidence") or 0.8),
                                            source=source))


def create_resume(db: Session, user: User, data: bytes, filename: str, title: str | None = None) -> Resume:
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {settings.max_upload_mb} MB.")
    try:
        doc = extract_text(data, filename)
    except DocumentError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": exc.code, "message": exc.message}) from exc
    parsed = parse_resume(doc.text)
    domain = predict_domain(get_registry().get("resume_classifier"), doc.text)
    path = _store_file(user.id, data, "." + doc.file_type)
    pdict = clean_json(parsed.to_dict())
    pdict["domain"] = domain
    resume = Resume(user_id=user.id, title=(title or Path(filename).stem)[:200], original_filename=Path(filename).name[:255],
                    file_type=doc.file_type, file_path=str(path), file_size=len(data), raw_text=doc.text, parsed=pdict,
                    parse_warnings=doc.warnings + parsed.warnings,
                    detected_category=domain["label"] if domain else None,
                    category_confidence=domain["confidence"] if domain else None)
    db.add(resume)
    db.flush()
    _sync_skills(db, resume, pdict["skills"], "parser")
    db.commit()
    db.refresh(resume)
    return resume


EDITABLE = {"name", "email", "phone", "location", "headline", "summary", "links", "education", "experience", "projects",
            "certifications", "achievements", "leadership"}


def update_parsed(db: Session, resume: Resume, changes: dict) -> Resume:
    """Apply user corrections to the extracted data. Skills can be given as names; unknown names are kept as 'Other'."""
    parsed = dict(resume.parsed or {})
    for k, v in changes.items():
        if k in EDITABLE and v is not None:
            parsed[k] = v
    if changes.get("skills") is not None:
        ex = get_skill_extractor()
        new = []
        for item in changes["skills"]:
            name = item if isinstance(item, str) else item.get("name", "")
            name = name.strip()
            if not name:
                continue
            canon = ex.canonicalize(name) or name
            info = ex.info(canon)
            new.append({"name": canon, "category": info["category"], "category_label": info["category_label"],
                        "type": info["type"], "evidence": "listed", "confidence": 1.0, "count": 1, "sections": ["skills"],
                        "proficiency": None, "contexts": []})
        parsed["skills"] = new
        parsed["skills_by_category"] = {}
        for s in new:
            parsed["skills_by_category"].setdefault(s["category_label"], []).append(s["name"])
        _sync_skills(db, resume, new, "user")
    resume.parsed = clean_json(parsed)
    resume.user_corrected = True
    db.commit()
    db.refresh(resume)
    return resume


def get_owned(db: Session, user: User, resume_id: int) -> Resume:
    r = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found.")
    return r


def delete_resume(db: Session, resume: Resume) -> None:
    try:
        Path(resume.file_path).unlink(missing_ok=True)
    except OSError:
        pass
    db.delete(resume)
    db.commit()
