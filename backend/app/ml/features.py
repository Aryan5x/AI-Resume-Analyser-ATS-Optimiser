"""
Resume-vs-job feature engineering, shared by:
  * the ATS scoring engine (components),
  * the fit classifier (training in ml/training and inference in the API).

Every feature is in [0, 1] unless stated, and each has an `applicable` flag so
the ATS score can re-normalise weights when the job ad does not state, e.g.,
an education requirement.
"""
from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

from app.nlp.jd_parser import ParsedJD, parse_job_description
from app.nlp.keywords import keyword_coverage
from app.nlp.preprocess import _stopwords, split_sentences
from app.nlp.resume_parser import DEGREE_RANK, ParsedResume, parse_resume

# Skills that can stand in for one another (partial credit, 0.5)
EQUIVALENCE_GROUPS = [
    {"PyTorch", "TensorFlow", "Keras", "JAX"},
    {"AWS", "Microsoft Azure", "Google Cloud Platform"},
    {"PostgreSQL", "MySQL", "SQL Server", "Oracle Database", "MariaDB", "SQLite"},
    {"MongoDB", "Cassandra", "DynamoDB", "Firebase", "NoSQL"},
    {"React", "Angular", "Vue.js", "Svelte", "Next.js"},
    {"Django", "Flask", "FastAPI"},
    {"Spring Boot", "Spring", "ASP.NET", "Express.js", "NestJS"},
    {"Tableau", "Power BI", "Looker", "Qlik"},
    {"Jenkins", "GitHub Actions", "GitLab CI", "CI/CD"},
    {"Java", "Kotlin", "Scala"},
    {"JavaScript", "TypeScript"},
    {"Apache Spark", "Hadoop", "Databricks", "PySpark"},
    {"Snowflake", "BigQuery", "Redshift", "Data Warehousing"},
    {"Docker", "Kubernetes"},
    {"Git", "GitHub", "GitLab", "Bitbucket"},
]
_EQ = {}
for g in EQUIVALENCE_GROUPS:
    for s in g:
        _EQ.setdefault(s, set()).update(g - {s})

# Skill -> skills that IMPLY it (full credit): listing PostgreSQL demonstrates SQL, FastAPI demonstrates Python, ...
IMPLIED_BY = {
    "SQL": {"PostgreSQL", "MySQL", "SQL Server", "Oracle Database", "SQLite", "MariaDB", "PL/SQL", "BigQuery", "Snowflake", "Redshift"},
    "Python": {"Django", "Flask", "FastAPI", "Pandas", "NumPy", "scikit-learn", "PyTorch", "TensorFlow", "PySpark", "Streamlit"},
    "JavaScript": {"React", "Angular", "Vue.js", "Node.js", "Next.js", "Express.js", "jQuery", "TypeScript", "Svelte"},
    "Java": {"Spring Boot", "Spring", "Hibernate"},
    "Machine Learning": {"scikit-learn", "PyTorch", "TensorFlow", "Keras", "XGBoost", "LightGBM", "Deep Learning"},
    "Deep Learning": {"PyTorch", "TensorFlow", "Keras", "Convolutional Neural Networks", "Recurrent Neural Networks"},
    "Git": {"GitHub", "GitLab", "Bitbucket"},
    "Cloud Computing": {"AWS", "Microsoft Azure", "Google Cloud Platform"},
    "Backend Development": {"FastAPI", "Django", "Flask", "Spring Boot", "Express.js", "Node.js", "ASP.NET", "NestJS"},
    "Frontend Development": {"React", "Angular", "Vue.js", "Next.js", "Svelte"},
    "Natural Language Processing": {"spaCy", "NLTK", "Hugging Face", "Sentence Transformers"},
    "Computer Vision": {"OpenCV", "YOLO", "MediaPipe"},
    "Docker": {"Docker Compose"},
    "NoSQL": {"MongoDB", "Cassandra", "DynamoDB", "Redis", "Firebase"},
}


def expand_implied(skills: set[str]) -> dict[str, str]:
    """{implied_skill: skill_that_implies_it} for implied skills not explicitly present."""
    out = {}
    for implied, sources in IMPLIED_BY.items():
        if implied not in skills:
            hit = sorted(sources & skills)
            if hit:
                out[implied] = hit[0]
    return out

ACTION_VERBS = set("""
achieved architected automated built collaborated configured created debugged delivered deployed designed developed
drove engineered enhanced established evaluated executed expanded facilitated generated implemented improved increased
integrated launched led maintained managed mentored migrated modeled monitored optimized orchestrated organized owned
pioneered prototyped published reduced refactored researched resolved scaled secured shipped simplified spearheaded
streamlined supported tested trained transformed analyzed analysed co-developed co-organize co-organized coordinated
benchmarked validated visualized strengthened refined lead leads organize organise support supports translated
""".split())
WEAK_STARTS = re.compile(r"^(responsible for|worked on|helped( with)?|assisted( with| in)?|involved in|participated in|"
                         r"duties included|tasked with|did|made|was responsible)\b", re.I)
METRIC = re.compile(r"(\d+(\.\d+)?\s*(%|percent|x\b|k\b|m\b|ms\b|fps|users|customers|requests|hours|days|\+))|"
                    r"[$₹€£]\s?\d|\b\d{2,}\b", re.I)


# ---------------------------------------------------------------------------- skills
def skill_coverage(jd_skills: list[dict], resume_skills: set[str], implied: dict[str, str] | None = None
                   ) -> tuple[float, list[str], list[str], list[dict]]:
    """Weighted coverage: full credit for present or implied skills, partial (0.5) for equivalent ones."""
    if not jd_skills:
        return float("nan"), [], [], []
    implied = implied if implied is not None else expand_implied(resume_skills)
    got = total = 0.0
    matched, missing, partial = [], [], []
    for s in jd_skills:
        w = s.get("weight", 1.0)
        total += w
        if s["name"] in resume_skills:
            got += w
            matched.append(s["name"])
        elif s["name"] in implied:
            got += w
            matched.append(s["name"])
            partial.append({"required": s["name"], "have": [implied[s["name"]]], "implied": True})
        else:
            alt = sorted(_EQ.get(s["name"], set()) & resume_skills)
            if alt:
                got += 0.5 * w
                partial.append({"required": s["name"], "have": alt})
            missing.append(s["name"])
    return got / total, matched, missing, partial


# ---------------------------------------------------------------------------- structure
def structure_report(resume: ParsedResume, text: str) -> dict:
    checks = []

    def add(key, label, passed, weight, detail):
        checks.append({"key": key, "label": label, "passed": bool(passed), "weight": weight, "detail": detail})

    secs = set(resume.sections_found)
    add("contact", "Contact details", resume.email or resume.phone, 0.12,
        "E-mail/phone found." if (resume.email or resume.phone) else "Add an e-mail address and phone number at the top.")
    add("summary", "Professional summary", "summary" in secs, 0.08,
        "Summary present." if "summary" in secs else "Add a 2-3 line summary aligned to your target role.")
    add("experience", "Experience or projects", secs & {"experience", "projects"}, 0.18,
        "Experience/projects section found." if secs & {"experience", "projects"} else "Add an Experience or Projects section.")
    add("education", "Education", "education" in secs or resume.education, 0.12,
        "Education found." if ("education" in secs or resume.education) else "Add an Education section.")
    add("skills", "Skills section", "skills" in secs, 0.12,
        "Dedicated skills section found." if "skills" in secs else "Add a dedicated Skills section so ATS parsers can find your skills.")
    nb = len(resume.bullets)
    add("bullets", "Bullet points", nb >= 3, 0.1, f"{nb} bullet points detected." if nb >= 3 else "Use bullet points for experience and projects.")
    wc = resume.word_count
    add("length", "Length", 250 <= wc <= 1100, 0.1,
        f"{wc} words." + ("" if 250 <= wc <= 1100 else (" Too short: add detail." if wc < 250 else " Long: tighten to 1-2 pages.")))
    if resume.bullets:
        first = [re.sub(r"^[^A-Za-z]+", "", b).split(" ")[0].lower() for b in resume.bullets]
        action = sum(1 for w in first if w in ACTION_VERBS or w.endswith("ed")) / len(first)
        weak = sum(1 for b in resume.bullets if WEAK_STARTS.match(b.strip()))
        quant = sum(1 for b in resume.bullets if METRIC.search(b)) / len(resume.bullets)
    else:
        action, weak, quant = 0.0, 0, 0.0
    add("action_verbs", "Strong action verbs", action >= 0.6 and weak == 0, 0.08,
        f"{action:.0%} of bullets start with an action verb" + (f"; {weak} start with weak phrases like 'worked on'." if weak else "."))
    add("metrics", "Quantified impact", quant >= 0.2, 0.05, f"{quant:.0%} of bullets contain numbers or metrics (aim for 20%+ where real figures exist).")
    toks = [t for t in re.findall(r"[a-z][a-z+#.]+", text.lower()) if t not in _stopwords()]
    top_ratio = Counter(toks).most_common(1)[0][1] / len(toks) if toks else 0
    # Honest resumes repeat a technology 3-5 times across roles; stuffing repeats MANY short items 5+ times
    # or adds an explicit keyword block. Thresholds checked against 150 real resumes (see notebook 05).
    items = [i.strip(" .").lower() for i in re.split(r"[,;\n|•]", text) if 0 < len(i.split()) <= 3]
    heavily_repeated = [k for k, c in Counter(items).items() if c >= 5 and len(k) > 1]
    stuffed = (len(toks) >= 150 and top_ratio > 0.12) or len(heavily_repeated) >= 4 \
        or bool(re.search(r"(?im)^\s*(hidden\s+)?keywords?\s*:?\s*$|\bkeywords?\s*:", text))
    add("no_stuffing", "No keyword stuffing", not stuffed, 0.05,
        "No suspicious keyword repetition." if not stuffed else "Repeated keyword blocks detected; ATS and recruiters penalise stuffing.")
    score = sum(c["weight"] for c in checks if c["passed"]) / sum(c["weight"] for c in checks)
    return {"score": round(score, 4), "checks": checks, "action_verb_ratio": round(action, 3),
            "weak_bullets": weak, "quantified_ratio": round(quant, 3)}


# ---------------------------------------------------------------------------- education / experience
def education_match(resume: ParsedResume, jd: ParsedJD) -> tuple[float, str]:
    if not jd.education_level:
        return float("nan"), "The job description does not state an education requirement."
    need = DEGREE_RANK.get(jd.education_level, 3)
    have = DEGREE_RANK.get(resume.highest_degree, 0) if resume.highest_degree else 0
    # A degree in progress counts: students are typically eligible for internships/new-grad roles
    level = 1.0 if have >= need else 0.6 if have == need - 1 else 0.0
    fields = {e.field_of_study for e in resume.education if e.field_of_study}
    if jd.education_fields:
        field_ok = bool(fields & set(jd.education_fields)) or ("data_ai" in jd.education_fields and "computer_science" in fields) \
                   or ("computer_science" in jd.education_fields and "data_ai" in fields)
        score = level * (1.0 if field_ok else 0.75)
    else:
        field_ok, score = True, level
    lvl_txt = (resume.highest_degree or "no degree found").replace("_", " ")
    msg = f"Requires {jd.education_level.replace('_', ' ')}; resume shows {lvl_txt}" + ("" if field_ok else " in a different field") + "."
    if not jd.education_required:
        msg += " (Equivalent experience is accepted.)"
        score = max(score, 0.6)
    return score, msg


def resume_years(resume: ParsedResume) -> float:
    months = resume.total_experience_months or 0
    yrs = months / 12.0
    if resume.claimed_years_experience:
        yrs = max(yrs, float(resume.claimed_years_experience))
    return round(yrs, 2)


def experience_match(resume: ParsedResume, jd: ParsedJD, semantic: float | None) -> tuple[float, dict]:
    yrs = resume_years(resume)
    need = jd.min_years_experience
    if need is None or need == 0:
        years_score = float("nan") if need is None else 1.0
    else:
        years_score = min(1.0, yrs / need)
    parts = [v for v in (years_score, semantic) if v is not None and not math.isnan(v)]
    score = float(np.mean(parts)) if parts else float("nan")
    return score, {"resume_years": yrs, "required_years": need, "years_score": None if math.isnan(years_score) else round(years_score, 3),
                   "semantic_relevance": None if semantic is None else round(semantic, 3)}


# ---------------------------------------------------------------------------- main
def experience_text(resume: ParsedResume, fallback: str) -> str:
    blocks = [resume.section_text.get(k, "") for k in ("experience", "projects", "leadership")]
    t = "\n".join(b for b in blocks if b).strip()
    return t or fallback


def compute_match_features(resume_text: str, jd_text: str, engine, vectorizer=None,
                           parsed_resume: ParsedResume | None = None, parsed_jd: ParsedJD | None = None) -> dict:
    r = parsed_resume or parse_resume(resume_text)
    jd = parsed_jd or parse_job_description(jd_text, vectorizer=vectorizer)
    rskills = {s["name"] for s in r.skills}
    implied = expand_implied(rskills)

    req_cov, req_match, req_miss, req_partial = skill_coverage(jd.required_skills, rskills, implied)
    pref_cov, pref_match, pref_miss, pref_partial = skill_coverage(jd.preferred_skills, rskills, implied)
    jd_all = set(jd.required_names + jd.preferred_names)
    jacc = len(jd_all & rskills) / len(jd_all | rskills) if (jd_all | rskills) else 0.0
    kw_cov, kw_found, kw_missing = keyword_coverage(jd.keywords, resume_text)

    sim = engine.score(resume_text, jd_text)
    resp = " ".join(jd.responsibilities) or jd_text
    exp_sem = engine.text_similarity(experience_text(r, resume_text), resp)
    exp_score, exp_detail = experience_match(r, jd, exp_sem)
    edu_score, edu_msg = education_match(r, jd)
    struct = structure_report(r, resume_text)

    nan = float("nan")
    return {
        # model features (numeric)
        "sim_tfidf": sim["raw"].get("tfidf", nan),
        "sim_word2vec": sim["raw"].get("word2vec", nan),
        "sim_sbert": sim["raw"].get("sbert", nan),
        "semantic": sim["score"],
        "required_coverage": req_cov,
        "preferred_coverage": pref_cov,
        "skill_jaccard": jacc,
        "keyword_coverage": kw_cov,
        "experience_score": exp_score,
        "experience_semantic": exp_sem,
        "years_ratio": exp_detail["years_score"] if exp_detail["years_score"] is not None else nan,
        "education_score": edu_score,
        "structure_score": struct["score"],
        "n_required": len(jd.required_skills),
        "n_resume_skills": len(rskills),
        "log_resume_words": math.log1p(r.word_count),
        # explanation payload (not model features)
        "_detail": {
            "similarity": sim,
            "required": {"matched": req_match, "missing": req_miss, "partial": req_partial},
            "preferred": {"matched": pref_match, "missing": pref_miss, "partial": pref_partial},
            "keywords": {"found": kw_found, "missing": kw_missing},
            "experience": exp_detail,
            "education": edu_msg,
            "structure": struct,
        },
    }


FIT_FEATURES = ["sim_tfidf", "sim_word2vec", "sim_sbert", "semantic", "required_coverage", "preferred_coverage",
                "skill_jaccard", "keyword_coverage", "experience_score", "experience_semantic", "years_ratio",
                "education_score", "structure_score", "n_required", "n_resume_skills", "log_resume_words"]


def best_evidence(requirements: list[str], resume_text: str, engine, top: int = 1) -> list[dict]:
    """For each JD requirement sentence, the most similar resume sentence (Pro: advanced semantic analysis)."""
    sents = [s for s in split_sentences(resume_text) if len(s.split()) >= 4][:120]
    reqs = [q for q in requirements if len(q.split()) >= 4][:20]
    if not sents or not reqs or engine.sbert is None:
        return []
    E_r = engine.embed(reqs)
    E_s = engine.embed(sents)
    sims = E_r @ E_s.T
    out = []
    for i, q in enumerate(reqs):
        j = int(np.argmax(sims[i]))
        raw = float(sims[i, j])
        out.append({"requirement": q, "evidence": sents[j], "similarity": round(engine.calibrate("sbert_sentence", raw), 3),
                    "raw": round(raw, 3), "strength": "strong" if raw >= 0.6 else "partial" if raw >= 0.4 else "weak"})
    return out
