"""
Resume bullet / section rewriting with a fabrication guard.

Every candidate (LLM or rule-based) passes `guard()`:
  * no number, percentage or metric that is not in the original text
  * no skill/technology that is not already in the original bullet or elsewhere
    in the user's resume (JD keywords are only used if the user has them)
  * meaning preserved: TF-IDF/SBERT similarity to the original above a floor
Rejected candidates are returned with the reason so the UI can show them
transparently instead of silently inserting invented achievements.
"""
from __future__ import annotations

import re

from app.nlp.skills import get_skill_extractor
from app.services.llm.providers import LLMError, get_provider

NUM = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|\+|x\b|k\b|m\b)?", re.I)

WEAK_TO_STRONG = [
    (r"^was responsible for\b", "Owned"), (r"^responsible for\b", "Owned"), (r"^worked on\b", "Developed"),
    (r"^helped (?:with|to|in)?\b", "Supported"), (r"^assisted (?:with|in)\b", "Supported"), (r"^involved in\b", "Contributed to"),
    (r"^participated in\b", "Contributed to"), (r"^tasked with\b", "Delivered"), (r"^made\b", "Built"), (r"^did\b", "Completed"),
    (r"^used\b", "Applied"), (r"^handled\b", "Managed"), (r"^in charge of\b", "Led"), (r"^duties included\b", "Handled"),
]
PRESENT_TO_PAST = {"build": "Built", "lead": "Led", "make": "Made", "write": "Wrote", "run": "Ran", "drive": "Drove",
                   "design": "Designed", "develop": "Developed", "create": "Created", "implement": "Implemented",
                   "manage": "Managed", "maintain": "Maintained", "support": "Supported", "organize": "Organized",
                   "analyze": "Analyzed", "test": "Tested", "deploy": "Deployed", "optimize": "Optimized", "improve": "Improved",
                   "collaborate": "Collaborated", "coordinate": "Coordinated", "co-organize": "Co-organized", "help": "Helped"}
FILLER = [(r"\bsuccessfully\s+", ""), (r"\bvarious\s+", ""), (r"\ba lot of\b", "many"), (r"\bin order to\b", "to"),
          (r"\butilized\b", "used"), (r"\butilizing\b", "using"), (r"\bvery\s+", ""), (r"\s+etc\.?", ""),
          (r"\bsome\s+(?=\w)", "")]

SYSTEM = (
    "You are an expert resume editor. You rewrite resume content to be clear, concise and impactful, with strong action "
    "verbs and ATS-friendly wording. Absolute rules: never invent achievements, metrics, numbers, percentages, tools, "
    "technologies, responsibilities, employers, titles or outcomes. Only use facts present in the ORIGINAL text or the "
    "RESUME CONTEXT. Use job-description terminology only where it truthfully describes what the original says. If the "
    "original lacks a metric, do not add one; you may mention in the rationale that the user could add a real metric."
)
BULLET_SCHEMA = {
    "type": "object",
    "properties": {"alternatives": {"type": "array", "items": {
        "type": "object",
        "properties": {"text": {"type": "string"}, "rationale": {"type": "string"},
                       "keywords_used": {"type": "array", "items": {"type": "string"}}},
        "required": ["text", "rationale", "keywords_used"], "additionalProperties": False}}},
    "required": ["alternatives"], "additionalProperties": False,
}


# --------------------------------------------------------------------------- guard
def _numbers(text: str) -> set[str]:
    return {re.sub(r"\s+", "", n.group(0)).rstrip(".,").lower() for n in NUM.finditer(text or "")}


def guard(original: str, candidate: str, resume_text: str, engine=None) -> list[str]:
    """Return a list of violations (empty = safe)."""
    problems = []
    new_nums = _numbers(candidate) - _numbers(original) - _numbers(resume_text)
    if new_nums:
        problems.append(f"adds numbers/metrics not in your resume: {', '.join(sorted(new_nums))}")
    ex = get_skill_extractor()
    allowed = ex.extract_names(original) | ex.extract_names(resume_text)
    added = {s for s in ex.extract_names(candidate) - allowed if ex.info(s)["type"] != "soft"}
    if added:
        problems.append(f"mentions skills/technologies not in your resume: {', '.join(sorted(added))}")
    if len(candidate.split()) > max(45, 2.2 * len(original.split())):
        problems.append("much longer than the original; likely adds new content")
    if engine is not None and original.strip():
        try:
            sim = engine.text_similarity(original, candidate)
            if sim < 0.35:
                problems.append("meaning drifts too far from the original")
        except Exception:  # noqa: BLE001 - similarity is advisory
            pass
    return problems


# --------------------------------------------------------------------------- rule-based
def _tidy(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" -•*")
    s = s[0].upper() + s[1:] if s else s
    return s if s.endswith((".", "!", "?")) else s + "."


def rule_rewrite(bullet: str, jd_skills: list[str] | None = None) -> list[dict]:
    """Deterministic rewrites of the SAME facts: stronger verbs, past tense, less filler, JD-canonical skill names."""
    base = bullet.strip(" -•*.")
    outs: list[dict] = []
    strong, changed_verb = base, False
    for pat, rep in WEAK_TO_STRONG:
        if re.search(pat, strong, re.I):
            strong = re.sub(pat, rep, strong, count=1, flags=re.I)
            changed_verb = True
            break
    first = strong.split(" ", 1)[0].lower()
    if first in PRESENT_TO_PAST:
        strong = PRESENT_TO_PAST[first] + strong[len(first):]
        changed_verb = True
    tight = strong
    for pat, rep in FILLER:
        tight = re.sub(pat, rep, tight, flags=re.I)
    if changed_verb:
        outs.append({"text": _tidy(strong), "rationale": "Starts with a strong past-tense action verb instead of a passive phrase.", "keywords_used": []})
    if tight != strong:
        outs.append({"text": _tidy(tight), "rationale": "Removes filler words for a tighter, scannable bullet.", "keywords_used": []})
    # align skill names with the job description's canonical terminology
    ex = get_skill_extractor()
    aligned, used = tight, []
    if jd_skills:
        jd = set(jd_skills)
        for alias, canon in sorted(ex.alias_to_skill.items(), key=lambda kv: -len(kv[0])):
            if canon in jd and alias != canon.lower() and len(alias) > 2:
                pat = r"(?<![\w.+#])" + re.escape(alias) + r"(?![\w+#])"
                if re.search(pat, aligned, re.I) and canon.lower() not in aligned.lower():
                    aligned = re.sub(pat, canon, aligned, count=1, flags=re.I)
                    used.append(canon)
    if used:
        outs.append({"text": _tidy(aligned), "rationale": "Uses the job description's exact names for skills you already mention.", "keywords_used": used})
    if not outs:
        outs.append({"text": _tidy(tight), "rationale": "Already concise; formatting normalised. Add a real metric if you have one.", "keywords_used": []})
    seen, uniq = set(), []
    for o in outs:
        if o["text"].lower() not in seen and o["text"].rstrip(".") != bullet.strip().rstrip("."):
            seen.add(o["text"].lower())
            uniq.append(o)
    return uniq or outs[:1]


# --------------------------------------------------------------------------- public API
def rewrite_bullet(bullet: str, resume_text: str, jd_text: str | None = None, jd_skills: list[str] | None = None,
                   jd_keywords: list[str] | None = None, target_role: str | None = None, n: int = 3, engine=None) -> dict:
    provider = get_provider()
    raw, used_provider, notice = [], provider.info(), None
    if provider.is_generative:
        prompt = (
            f"ORIGINAL BULLET:\n{bullet}\n\n"
            f"TARGET ROLE: {target_role or 'not specified'}\n"
            f"JOB-DESCRIPTION SKILLS: {', '.join(jd_skills or []) or 'none'}\n"
            f"JOB-DESCRIPTION KEYWORDS: {', '.join(jd_keywords or []) or 'none'}\n\n"
            f"RESUME CONTEXT (the only facts you may use):\n{resume_text[:6000]}\n\n"
            f"Write {n} improved alternatives of the ORIGINAL BULLET. Each must keep the original meaning, start with a strong "
            "action verb, stay under 35 words, and use job terminology only where it is truthful for this bullet."
        )
        try:
            raw = provider.generate_json(SYSTEM, prompt, BULLET_SCHEMA).get("alternatives", [])[:n]
        except LLMError as exc:
            notice = f"{exc} Showing rule-based suggestions instead."
            used_provider = {"provider": "rule_based", "model": "deterministic-rules-v1", "fallback_from": provider.name}
            raw = rule_rewrite(bullet, jd_skills)
    else:
        raw = rule_rewrite(bullet, jd_skills)
    accepted, rejected = [], []
    for alt in raw:
        text = (alt.get("text") or "").strip()
        if not text:
            continue
        issues = guard(bullet, text, resume_text, engine)
        item = {"text": text, "rationale": alt.get("rationale", ""), "keywords_used": alt.get("keywords_used", [])}
        (rejected if issues else accepted).append({**item, "issues": issues} if issues else item)
    return {"original": bullet, "alternatives": accepted, "rejected": rejected, "provider": used_provider, "notice": notice}


SECTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "bullets": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "text": {"type": "string"}, "rationale": {"type": "string"}},
            "required": ["id", "text", "rationale"], "additionalProperties": False}},
        "skills_order": {"type": "array", "items": {"type": "string"}},
        "recommendations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "bullets", "skills_order", "recommendations"], "additionalProperties": False,
}


def optimize_sections(parsed: dict, resume_text: str, jd_parsed: dict | None, target_role: str | None,
                      target_company: str | None, engine=None) -> dict:
    """Pro: tailor summary, every bullet and the skills order to a target job. All outputs pass the guard."""
    jd_parsed = jd_parsed or {}
    jd_skills = [s["name"] for s in jd_parsed.get("required_skills", []) + jd_parsed.get("preferred_skills", [])]
    bullets = []
    for kind in ("experience", "projects"):
        for i, e in enumerate(parsed.get(kind, [])):
            for j, b in enumerate(e.get("bullets", [])):
                bullets.append({"id": f"{kind}-{i}-{j}", "section": kind, "entry": e.get("title", ""), "text": b})
    skills = [s["name"] for s in parsed.get("skills", []) if s.get("type") == "technical"]
    provider = get_provider()
    result, info, notice = None, provider.info(), None
    if provider.is_generative:
        prompt = (
            f"TARGET ROLE: {target_role or jd_parsed.get('title') or 'not specified'}\nTARGET COMPANY: {target_company or 'not specified'}\n"
            f"JOB SKILLS: {', '.join(jd_skills) or 'none'}\nJOB RESPONSIBILITIES: {' | '.join(jd_parsed.get('responsibilities', [])[:10])}\n\n"
            f"RESUME (only facts you may use):\n{resume_text[:8000]}\n\nBULLETS (rewrite each, keep ids):\n"
            + "\n".join(f"[{b['id']}] {b['text']}" for b in bullets[:40])
            + f"\n\nCURRENT SKILLS: {', '.join(skills)}\n\n"
            "Return: a 2-3 sentence professional summary tailored to the target built only from resume facts; a rewritten "
            "version of every bullet (same id); the current skills reordered with the most job-relevant first (do not add "
            "skills); and up to 6 recommendations of things the user could truthfully add or learn (phrase them as suggestions, "
            "never as claims)."
        )
        try:
            result = provider.generate_json(SYSTEM, prompt, SECTIONS_SCHEMA)
        except LLMError as exc:
            notice = f"{exc} Showing rule-based suggestions instead."
            info = {"provider": "rule_based", "model": "deterministic-rules-v1", "fallback_from": provider.name}
    if result is None:
        result = _rule_sections(parsed, bullets, skills, jd_skills, target_role or jd_parsed.get("title"))

    out_bullets, rejected = [], []
    by_id = {b["id"]: b for b in bullets}
    for nb in result.get("bullets", []):
        orig = by_id.get(nb.get("id"))
        if not orig or not nb.get("text"):
            continue
        issues = guard(orig["text"], nb["text"], resume_text, engine)
        row = {**orig, "suggested": nb["text"], "rationale": nb.get("rationale", "")}
        (rejected if issues else out_bullets).append({**row, "issues": issues} if issues else row)
    summary_issues = guard(parsed.get("summary") or "", result.get("summary", ""), resume_text, None)
    skills_order = [s for s in result.get("skills_order", []) if s in skills] + [s for s in skills if s not in result.get("skills_order", [])]
    return {
        "summary": {"original": parsed.get("summary", ""), "suggested": result.get("summary", "") if not summary_issues else "",
                    "issues": summary_issues},
        "bullets": out_bullets, "rejected": rejected, "skills": {"original": skills, "suggested": skills_order},
        "recommendations": result.get("recommendations", []), "provider": info, "notice": notice,
        "policy": "Suggestions never add achievements, metrics or technologies that are not already in your resume.",
    }


def _rule_sections(parsed: dict, bullets: list[dict], skills: list[str], jd_skills: list[str], role: str | None) -> dict:
    jd = set(jd_skills)
    ordered = sorted(skills, key=lambda s: (s not in jd, skills.index(s)))
    edu = (parsed.get("education") or [{}])[0]
    degree = (edu.get("degree") or "").split("|")[0].strip()
    top = [s for s in ordered if s in jd][:4] or ordered[:4]
    n_proj, n_exp = len(parsed.get("projects", [])), len(parsed.get("experience", []))
    parts = [f"{degree or 'Candidate'}" + (f" targeting {role} roles" if role else "")]
    if top:
        parts.append(f"with hands-on work in {', '.join(top[:-1]) + ' and ' + top[-1] if len(top) > 1 else top[0]}")
    tail = []
    if n_exp:
        tail.append(f"{n_exp} role{'s' if n_exp > 1 else ''}")
    if n_proj:
        tail.append(f"{n_proj} project{'s' if n_proj > 1 else ''}")
    summary = " ".join(parts) + "." + (f" Experience spans {' and '.join(tail)} described below." if tail else "")
    new_bullets = []
    for b in bullets:
        alts = rule_rewrite(b["text"], jd_skills)
        if alts and alts[0]["text"].rstrip(".") != b["text"].rstrip("."):
            new_bullets.append({"id": b["id"], "text": alts[0]["text"], "rationale": alts[0]["rationale"]})
    missing = [s for s in jd_skills if s not in set(skills)][:5]
    recs = [f"If you have real experience with {s}, add it with a concrete example; otherwise consider learning it." for s in missing]
    return {"summary": summary, "bullets": new_bullets, "skills_order": ordered, "recommendations": recs}
