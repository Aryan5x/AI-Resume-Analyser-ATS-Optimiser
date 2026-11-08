"""
Job-market skill profiles (used by the Pro career-assistant features).

Sources
  * data_jobs (Apache-2.0): 785k real 2023 job postings for 10 data/software roles,
    with company names and NLP-extracted skill lists.
      -> skill frequency per role, per role in India, per company, per company x role
  * Resume Atlas (MIT): 43 occupational categories.
      -> skills common in RESUMES of people in each category (clearly labelled as
         resume-derived, not employer requirements)

Every profile records its source and sample size so the UI can say, e.g.,
"62% of 312 Amazon Data Scientist postings (data_jobs, 2023) mention SQL".
"""
from __future__ import annotations

import ast
import re
from collections import Counter

import joblib
import pandas as pd

try:
    from ml.training.common import DATA_RAW, EVAL, MODELS, now, require, save_json
    from ml.training.train_classifier import load_and_clean
except ImportError:
    from common import DATA_RAW, EVAL, MODELS, now, require, save_json
    from train_classifier import load_and_clean

from app.nlp.skills import get_skill_extractor  # noqa: E402

COMPANY_PATTERNS = {
    "Google": r"^google\b", "Microsoft": r"^microsoft\b", "Amazon": r"^(amazon|aws\b)", "Meta": r"^(meta\b|meta platforms|facebook)",
    "NVIDIA": r"^nvidia\b", "Adobe": r"^adobe\b", "Apple": r"^apple( inc\.?)?$", "Netflix": r"^netflix\b", "IBM": r"^ibm\b",
    "Oracle": r"^oracle\b", "Salesforce": r"^salesforce\b", "Uber": r"^uber$", "Intel": r"^intel( corporation)?$",
    "Accenture": r"^accenture\b", "Deloitte": r"^deloitte\b", "Infosys": r"^infosys\b", "Capgemini": r"^capgemini\b",
    "JPMorgan Chase": r"^(jpmorgan|jp morgan|j\.p\. morgan)", "Goldman Sachs": r"^goldman sachs\b", "Walmart": r"^walmart\b",
    "Cisco": r"^cisco\b", "Qualcomm": r"^qualcomm\b", "Samsung": r"^samsung\b", "Visa": r"^visa( inc\.?)?$",
    "PayPal": r"^paypal\b", "Spotify": r"^spotify\b", "LinkedIn": r"^linkedin\b", "Airbnb": r"^airbnb\b",
    "Wipro": r"^wipro\b", "Tata Consultancy Services": r"^(tata consultancy|tcs$)", "Flipkart": r"^flipkart\b", "Atlassian": r"^atlassian\b",
}
MIN_ROLE = 15
TOP_K = 40


def _canon_company(name) -> str | None:
    if not isinstance(name, str):  # missing company names are NaN floats in the CSV
        return None
    n = name.strip().lower()
    for canon, pat in COMPANY_PATTERNS.items():
        if re.search(pat, n):
            return canon
    return None


def _skill_table(lists: pd.Series, n: int, ex) -> list[dict]:
    c = Counter()
    for skills in lists:
        c.update(set(skills))
    out = []
    for raw, k in c.most_common(TOP_K):
        canon = ex.canonicalize(raw) or ex.canonicalize(raw.replace("_", " ")) or raw.title()
        info = ex.info(canon)
        out.append({"name": canon, "raw": raw, "count": int(k), "frequency": round(k / n, 4), "category": info["category_label"]})
    return out


def build_postings_profiles(ex) -> dict:
    df = pd.read_csv(require(DATA_RAW / "data_jobs.csv"),
                     usecols=["job_title_short", "company_name", "job_skills", "job_country", "job_no_degree_mention"])
    df = df.dropna(subset=["job_skills"])
    df["skills"] = df["job_skills"].map(lambda s: [x.strip().lower() for x in ast.literal_eval(s)])
    df["company"] = df["company_name"].map(_canon_company)
    roles, roles_india, companies = {}, {}, {}
    for role, g in df.groupby("job_title_short"):
        roles[role] = {"n_postings": len(g), "skills": _skill_table(g.skills, len(g), ex),
                       "no_degree_mention_rate": round(float(g.job_no_degree_mention.mean()), 3)}
        gi = g[g.job_country == "India"]
        if len(gi) >= MIN_ROLE:
            roles_india[role] = {"n_postings": len(gi), "skills": _skill_table(gi.skills, len(gi), ex)}
    for comp, g in df[df.company.notna()].groupby("company"):
        prof = {"n_postings": len(g), "skills": _skill_table(g.skills, len(g), ex), "roles": {}}
        for role, gr in g.groupby("job_title_short"):
            if len(gr) >= MIN_ROLE:
                prof["roles"][role] = {"n_postings": len(gr), "skills": _skill_table(gr.skills, len(gr), ex)}
        companies[comp] = prof
    return {"roles": roles, "roles_india": roles_india, "companies": companies, "n_postings": len(df)}


def build_resume_profiles(ex) -> dict:
    df, _ = load_and_clean()
    out = {}
    for cat, g in df.groupby("category"):
        lists = g["text"].map(lambda t: [m.name for m in ex.extract(t) if m.type in ("technical", "certification")])
        c = Counter()
        for skills in lists:
            c.update(set(skills))
        n = len(g)
        out[cat] = {"n_resumes": n, "skills": [{"name": s, "count": k, "frequency": round(k / n, 4), "category": ex.info(s)["category_label"]}
                                               for s, k in c.most_common(TOP_K)]}
    return out


def run(save: bool = True, verbose: bool = True) -> dict:
    ex = get_skill_extractor()
    postings = build_postings_profiles(ex)
    resumes = build_resume_profiles(ex)
    profiles = {
        "version": "1.0.0", "created_at": now(),
        "sources": {
            "postings": {"name": "data_jobs (Luke Barousse)", "license": "Apache-2.0", "year": 2023,
                         "url": "https://huggingface.co/datasets/lukebarousse/data_jobs", "n_postings": postings["n_postings"],
                         "note": "Real job postings for data/software roles; skills were extracted by the dataset author."},
            "resumes": {"name": "Resume Atlas", "license": "MIT", "url": "https://huggingface.co/datasets/ahmedheakl/resume-atlas",
                        "note": "Skills common in resumes of people in each category (not employer requirements)."},
        },
        "role_postings": postings["roles"], "role_postings_india": postings["roles_india"],
        "companies": postings["companies"], "role_resumes": resumes,
    }
    if verbose:
        print(f"{len(postings['roles'])} posting roles, {len(postings['companies'])} companies, {len(resumes)} resume categories")
        for c in ("Google", "Amazon", "NVIDIA"):
            if c in postings["companies"]:
                p = postings["companies"][c]
                print(c, p["n_postings"], list(p["roles"]), [s["name"] for s in p["skills"][:8]])
    if save:
        joblib.dump(profiles, MODELS / "job_market_profiles.pkl")
        summary = {"sources": profiles["sources"], "roles": {r: v["n_postings"] for r, v in postings["roles"].items()},
                   "companies": {c: {"n": v["n_postings"], "roles": list(v["roles"])} for c, v in postings["companies"].items()}}
        save_json(summary, EVAL / "market_profiles_summary.json")
    return profiles


if __name__ == "__main__":
    run()
