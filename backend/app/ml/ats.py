"""
Transparent, weighted ATS-compatibility scoring.

score = 100 * sum_i(w_i * c_i) / sum_i(w_i)   over components that APPLY to this job

Components (each in [0, 1]) come from app.ml.features. Weights live in
models/ats_scoring_config.pkl (defaults below), produced and validated by
ml/training/tune_ats.py against labelled resume/job pairs.

This is an ESTIMATED compatibility score. It is not the score of any
employer's proprietary ATS.
"""
from __future__ import annotations

import math

DEFAULT_WEIGHTS = {
    "required_skills": 0.30,
    "preferred_skills": 0.15,
    "semantic_similarity": 0.20,
    "experience": 0.15,
    "keywords": 0.10,
    "education": 0.05,
    "structure": 0.05,
}
COMPONENT_SOURCE = {
    "required_skills": "required_coverage",
    "preferred_skills": "preferred_coverage",
    "semantic_similarity": "semantic",
    "experience": "experience_score",
    "keywords": "keyword_coverage",
    "education": "education_score",
    "structure": "structure_score",
}
LABELS = {
    "required_skills": "Required skills",
    "preferred_skills": "Preferred skills",
    "semantic_similarity": "Semantic similarity",
    "experience": "Experience relevance",
    "keywords": "Keyword coverage",
    "education": "Education",
    "structure": "Resume structure",
}
DISCLAIMER = ("This is an estimated compatibility score computed by this application's own NLP/ML pipeline. "
              "Employers use proprietary ATS software whose scoring is not public; real results will differ.")


def rating(score: float) -> str:
    return "Excellent" if score >= 80 else "Good" if score >= 65 else "Fair" if score >= 50 else "Needs work"


def _isnan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def component_values(features: dict) -> dict:
    return {k: features.get(src) for k, src in COMPONENT_SOURCE.items()}


def ats_score_from_components(values: dict, weights: dict) -> float:
    num = den = 0.0
    for k, w in weights.items():
        v = values.get(k)
        if _isnan(v):
            continue
        num += w * float(v)
        den += w
    return 100.0 * num / den if den else 0.0


DEFAULT_STUFFING_PENALTY = 0.12  # fraction of the score removed when keyword stuffing is detected


class ATSScorer:
    def __init__(self, config: dict | None = None):
        cfg = config or {}
        self.weights = dict(cfg.get("weights", DEFAULT_WEIGHTS))
        self.version = cfg.get("version", "default")
        self.validation = cfg.get("validation", {})
        self.stuffing_penalty = float(cfg.get("stuffing_penalty", DEFAULT_STUFFING_PENALTY))

    def score(self, features: dict) -> dict:
        d = features.get("_detail", {})
        values = component_values(features)
        overall = ats_score_from_components(values, self.weights)
        penalties = []
        stuffing = next((c for c in d.get("structure", {}).get("checks", []) if c["key"] == "no_stuffing"), None)
        if stuffing is not None and not stuffing["passed"] and self.stuffing_penalty > 0:
            # Guardrail: without it, repeating keywords raises keyword/skill coverage and beats honest resumes
            # (observed in the synthetic robustness check). Recruiters and many ATS penalise stuffing too.
            pts = overall * self.stuffing_penalty
            overall -= pts
            penalties.append({"reason": "Keyword stuffing detected (repeated keyword blocks)", "points": round(pts, 1)})
        applicable_w = sum(w for k, w in self.weights.items() if not _isnan(values.get(k)))
        breakdown = []
        for k, w in self.weights.items():
            v = values.get(k)
            na = _isnan(v)
            breakdown.append({
                "key": k, "label": LABELS[k], "weight": w,
                "effective_weight": 0.0 if na else round(w / applicable_w, 4),
                "score": None if na else round(100 * float(v), 1),
                "contribution": 0.0 if na else round(100 * w * float(v) / applicable_w, 2),
                "applicable": not na,
                "explanation": self._explain(k, v, d),
            })
        return {"overall": round(overall, 1), "rating": rating(overall), "breakdown": breakdown, "penalties": penalties,
                "weights_version": self.version, "disclaimer": DISCLAIMER}

    @staticmethod
    def _explain(key: str, v, d: dict) -> str:
        if key == "required_skills":
            r = d.get("required", {})
            if _isnan(v):
                return "No required skills were detected in the job description."
            n = len(r.get("matched", [])) + len(r.get("missing", []))
            txt = f"{len(r.get('matched', []))} of {n} required skills found."
            implied = [p for p in r.get("partial", []) if p.get("implied")]
            related = [p for p in r.get("partial", []) if not p.get("implied")]
            if implied:
                txt += " Implied by your skills: " + ", ".join(f"{p['required']} (via {p['have'][0]})" for p in implied[:3]) + "."
            if related:
                txt += " Partial credit for related skills: " + ", ".join(f"{p['have'][0]} for {p['required']}" for p in related[:3]) + "."
            return txt
        if key == "preferred_skills":
            p = d.get("preferred", {})
            if _isnan(v):
                return "The job description lists no separate preferred skills; weight redistributed."
            n = len(p.get("matched", [])) + len(p.get("missing", []))
            return f"{len(p.get('matched', []))} of {n} preferred skills found."
        if key == "semantic_similarity":
            s = d.get("similarity", {})
            return f"Overall meaning-level similarity using the '{s.get('method', '?')}' model (0-100 after calibration)."
        if key == "experience":
            e = d.get("experience", {})
            if e.get("required_years"):
                return f"Job asks for {e['required_years']:g}+ years; about {e.get('resume_years', 0):g} years detected from dated roles. Relevance of your experience/projects to the responsibilities is also measured."
            return "No years requirement stated; scored on how closely your experience and projects match the responsibilities."
        if key == "keywords":
            k = d.get("keywords", {})
            return f"{len(k.get('found', []))} of {len(k.get('found', [])) + len(k.get('missing', []))} important job keywords appear in your resume."
        if key == "education":
            return d.get("education", "")
        if key == "structure":
            s = d.get("structure", {})
            failed = [c["label"] for c in s.get("checks", []) if not c["passed"]]
            return "All structure checks passed." if not failed else "Needs attention: " + ", ".join(failed) + "."
        return ""
