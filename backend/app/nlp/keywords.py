"""TF-IDF keyword extraction and keyword-coverage checks."""
from __future__ import annotations

import re

import numpy as np

from app.nlp.preprocess import normalize_for_model

# Words that score high on TF-IDF in job ads but say nothing about the job itself
GENERIC = set("""
experience team work role ability strong skill skills knowledge job candidate position company opportunity
year years required requirement preferred plus including understanding environment excellent good great
business client clients customer support across within level new using use working must able well based
benefit benefits salary pay equal employer opportunity applicant status law hour hours time full part
contract location remote hybrid onsite office please apply application day week month responsibility
responsibilities description summary qualification qualifications duty duties etc per related relevant
minimum one two three four five six seven eight nine ten various multiple ensure provide provides make
help need needed looking seeking join us our you your we they their highly key core best world leading
""".split())


def extract_keywords(text: str, vectorizer, top_n: int = 25) -> list[dict]:
    """Top TF-IDF terms of `text` under a fitted vectorizer (unigrams + bigrams)."""
    if vectorizer is None or not text:
        return _fallback_keywords(text, top_n)
    norm = normalize_for_model(text)
    vec = vectorizer.transform([norm])
    if vec.nnz == 0:
        return []
    feats = vectorizer.get_feature_names_out()
    row = vec.tocoo()
    order = np.argsort(-row.data)
    out, seen = [], set()
    for idx in order:
        term = feats[row.col[idx]]
        toks = term.split()
        if any(t in GENERIC or t.isdigit() or len(t) < 2 for t in toks):
            continue
        if any(t in seen for t in toks) and len(toks) == 1:
            continue
        seen.update(toks)
        out.append({"term": term, "weight": round(float(row.data[idx]), 4)})
        if len(out) >= top_n:
            break
    return out


def _fallback_keywords(text: str, top_n: int) -> list[dict]:
    from collections import Counter
    toks = [t for t in normalize_for_model(text or "").split() if t not in GENERIC and len(t) > 2]
    return [{"term": t, "weight": round(c / max(1, len(toks)), 4)} for t, c in Counter(toks).most_common(top_n)]


def keyword_present(term: str, normalized_resume: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", normalized_resume) is not None


def keyword_coverage(keywords: list[dict], resume_text: str) -> tuple[float, list[str], list[str]]:
    """Weighted share of JD keywords that appear in the (normalized) resume."""
    if not keywords:
        return 0.0, [], []
    norm = normalize_for_model(resume_text)
    found, missing, w_found, w_total = [], [], 0.0, 0.0
    for k in keywords:
        w_total += k["weight"]
        if keyword_present(k["term"], norm):
            found.append(k["term"])
            w_found += k["weight"]
        else:
            missing.append(k["term"])
    return (w_found / w_total if w_total else 0.0), found, missing
