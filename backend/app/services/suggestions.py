"""Deterministic, explainable resume improvement suggestions derived from the analysis features."""
from __future__ import annotations

import math

from app.ml.features import WEAK_STARTS


def _nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def build_suggestions(features: dict, resume_skills: set[str], bullets: list[str]) -> list[dict]:
    d = features["_detail"]
    out: list[dict] = []

    def add(priority, category, title, detail):
        out.append({"priority": priority, "category": category, "title": title, "detail": detail})

    req_missing = d["required"]["missing"]
    if req_missing:
        add("high", "skills", f"Address {len(req_missing)} missing required skill(s)",
            "The job lists " + ", ".join(req_missing[:8]) + ". If you genuinely have any of these, add them to your Skills section "
            "and show them in a project or experience bullet. If not, treat them as learning priorities; do not list skills you don't have.")
    for p in d["required"]["partial"][:3]:
        add("medium", "skills", f"Connect {', '.join(p['have'])} to {p['required']}",
            f"You list {', '.join(p['have'])}, which is related to the required {p['required']}. Mention transferable experience explicitly.")
    pref_missing = d["preferred"]["missing"]
    if pref_missing:
        add("medium", "skills", "Consider the preferred skills", "Nice-to-have skills you could highlight or learn: " + ", ".join(pref_missing[:8]) + ".")
    kw = d["keywords"]["missing"]
    if kw:
        add("medium", "keywords", "Mirror important job terminology",
            "These job keywords are absent from your resume: " + ", ".join(kw[:10]) + ". Use the employer's wording where it truthfully describes your work.")
    s = d["structure"]
    for c in s["checks"]:
        if not c["passed"]:
            pr = "high" if c["key"] in ("contact", "experience", "skills") else "medium" if c["key"] in ("education", "bullets", "action_verbs", "no_stuffing") else "low"
            add(pr, "structure", c["label"], c["detail"])
    weak = [b for b in bullets if WEAK_STARTS.match(b.strip())]
    if weak:
        add("medium", "writing", f"Rewrite {len(weak)} weak bullet opening(s)",
            f"For example: \"{weak[0][:90]}\". Start with a strong action verb (Built, Designed, Implemented). Try the Optimizer's bullet rewriter.")
    e = d["experience"]
    if e.get("required_years") and e.get("years_score") is not None and e["years_score"] < 1:
        add("high" if e["years_score"] < 0.5 else "medium", "experience", "Experience gap",
            f"The role asks for {e['required_years']:g}+ years; about {e['resume_years']:g} were detected from dated roles. Make sure all "
            "roles and internships include start and end dates, and emphasise relevant projects.")
    if not _nan(features.get("experience_semantic")) and features["experience_semantic"] < 0.4:
        add("medium", "experience", "Align experience with the responsibilities",
            "Your experience and project descriptions read differently from this job's responsibilities. Lead with the work most similar to what the role describes.")
    if not _nan(features.get("education_score")) and features["education_score"] < 1:
        add("low", "education", "Education requirement", d["education"])
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda x: order[x["priority"]])
