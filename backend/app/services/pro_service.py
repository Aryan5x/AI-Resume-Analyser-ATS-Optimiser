"""
Pro: AI career assistant.

Requirement sources (always labelled in the output):
  job_description  - ACTUAL requirements from a job description the user provided
  company_postings - share of real postings for this company+role (data_jobs, 2023)
  role_postings    - share of real postings for this role (data_jobs, 2023)
  role_resumes     - share of resumes in this occupation that list the skill (Resume Atlas) -> INFERRED
No source claims to know a company's internal ATS or confidential hiring criteria.

Personalisation: every recommendation is computed against the user's parsed
resume (skills with evidence, projects, years, education) so two users with
different resumes get different projects, gaps and roadmaps.
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.ml.registry import get_registry
from app.nlp.jd_parser import parse_job_description
from app.nlp.resume_parser import DEGREE_RANK
from app.nlp.skills import get_skill_extractor
from app.services.llm.providers import LLMError, get_provider

DATA = Path(__file__).resolve().parents[1] / "data"

POSTING_ROLE_RULES = [
    (r"senior.*data scientist|data scientist.*senior", "Senior Data Scientist"),
    (r"senior.*data engineer", "Senior Data Engineer"), (r"senior.*data analyst", "Senior Data Analyst"),
    (r"machine learning|\bml\b|\bai\b|artificial intelligence|deep learning|nlp|computer vision|applied scien", "Machine Learning Engineer"),
    (r"data scien", "Data Scientist"), (r"data engineer|etl|big data|analytics engineer", "Data Engineer"),
    (r"data analyst|bi analyst|reporting analyst|product analyst", "Data Analyst"), (r"business analyst", "Business Analyst"),
    (r"cloud|devops|\bsre\b|site reliability|platform engineer|infrastructure", "Cloud Engineer"),
    (r"software|developer|engineer|\bsde\b|backend|back-end|full.?stack|programmer", "Software Engineer"),
]
RESUME_ROLE_RULES = [
    (r"react|front.?end|ui developer|ui engineer", "React Developer"), (r"web design|web developer", "Web Designing"),
    (r"java\b", "Java Developer"), (r"python", "Python Developer"), (r"\.net|dotnet|c#", "DotNet Developer"),
    (r"devops|sre|site reliability", "DevOps"), (r"security|cyber|soc|penetration|appsec", "Network Security Engineer"),
    (r"\bqa\b|test|sdet|quality", "Testing"), (r"blockchain|web3", "Blockchain"), (r"sql developer", "SQL Developer"),
    (r"database|dba", "Database"), (r"etl", "ETL Developer"), (r"sap", "SAP Developer"), (r"data scien|machine learning|\bml\b|\bai\b", "Data Science"),
    (r"business analyst", "Business Analyst"), (r"android|ios|mobile", "Information Technology"),
]
LEVEL_FROM_YEARS = [(0.0, "student"), (1.0, "entry"), (3.0, "mid"), (6.0, "senior")]


@lru_cache(maxsize=1)
def catalog() -> list[dict]:
    return json.loads((DATA / "project_catalog.json").read_text(encoding="utf-8"))["projects"]


@lru_cache(maxsize=1)
def kb() -> dict:
    return json.loads((DATA / "career_kb.json").read_text(encoding="utf-8"))


def market() -> dict:
    return get_registry().get("job_market_profiles") or {}


def role_family(role: str | None) -> str:
    r = (role or "").lower()
    best, best_len = "backend", 0
    for fam, cues in kb()["role_families"].items():
        for c in cues:
            if c in r and len(c) > best_len:
                best, best_len = fam, len(c)
    return best


def meta_options() -> dict:
    m = market()
    companies = sorted(set(m.get("companies", {})) | set(kb()["companies"]))
    roles = sorted(set(m.get("role_postings", {})) | {r for r in m.get("role_resumes", {})})
    return {"companies": companies, "roles": roles, "levels": ["student", "entry", "mid", "senior"],
            "sources": m.get("sources", {}), "careers_pages": {c: v["careers_url"] for c, v in kb()["companies"].items()}}


# --------------------------------------------------------------------------- market context
def _match_rule(role: str, rules) -> str | None:
    r = (role or "").lower()
    for pat, target in rules:
        if re.search(pat, r):
            return target
    return None


def canonical_company(name: str | None) -> str | None:
    if not name:
        return None
    comps = list(market().get("companies", {})) + list(kb()["companies"])
    low = name.strip().lower()
    for c in comps:
        if c.lower() == low or low.startswith(c.lower()) or c.lower().startswith(low):
            return c
    close = difflib.get_close_matches(name.strip(), comps, n=1, cutoff=0.8)
    return close[0] if close else name.strip()


def market_context(role: str | None, company: str | None) -> dict:
    m = market()
    ctx = {"role_input": role, "company": canonical_company(company), "posting_role": None, "resume_role": None,
           "company_role": None, "notes": []}
    pr = m.get("role_postings", {})
    prole = _match_rule(role or "", POSTING_ROLE_RULES)
    if prole in pr:
        ctx["posting_role"] = prole
    rr = m.get("role_resumes", {})
    rrole = _match_rule(role or "", RESUME_ROLE_RULES) or (difflib.get_close_matches(role or "", list(rr), n=1, cutoff=0.5) or [None])[0]
    if rrole in rr:
        ctx["resume_role"] = rrole
    comp = m.get("companies", {}).get(ctx["company"] or "")
    if comp:
        if prole and prole in comp["roles"]:
            ctx["company_role"] = prole
        elif comp["roles"]:
            ctx["notes"].append(f"No {prole or role} postings for {ctx['company']} in the dataset; company-wide postings are used.")
    elif company:
        ctx["notes"].append(f"No public postings for {company} are in the bundled dataset; recommendations use the job description you provide and role-level market data.")
    return ctx


def build_requirements(jd: dict | None, ctx: dict) -> list[dict]:
    """Merge requirement sources into one list with importance in [0,1] and explicit provenance."""
    m = market()
    ex = get_skill_extractor()
    reqs: dict[str, dict] = {}

    def add(name, importance, source, detail, actual=False):
        info = ex.info(name)
        if info["type"] == "soft":
            return
        r = reqs.setdefault(name, {"name": name, "category": info["category_label"], "importance": 0.0, "sources": [], "actual": False})
        r["importance"] = max(r["importance"], round(importance, 3))
        r["sources"].append({"source": source, "detail": detail})
        r["actual"] = r["actual"] or actual

    if jd:
        for s in jd.get("required_skills", []):
            add(s["name"], 1.0, "job_description", "Required in the job description you provided", True)
        for s in jd.get("preferred_skills", []):
            add(s["name"], 0.6, "job_description", "Preferred in the job description you provided", True)
    comp = m.get("companies", {}).get(ctx.get("company") or "")
    if comp:
        block = comp["roles"].get(ctx["company_role"]) if ctx.get("company_role") else comp
        label = f"{ctx['company']} {ctx['company_role'] or ''}".strip()
        for s in block["skills"]:
            if s["frequency"] >= 0.12:
                add(s["name"], 0.85 * min(1.0, s["frequency"] * 1.6), "company_postings",
                    f"Mentioned in {s['frequency']:.0%} of {block['n_postings']} {label} postings (data_jobs, 2023)")
    if ctx.get("posting_role"):
        p = m["role_postings"][ctx["posting_role"]]
        for s in p["skills"]:
            if s["frequency"] >= 0.12:
                add(s["name"], 0.75 * min(1.0, s["frequency"] * 1.6), "role_postings",
                    f"Mentioned in {s['frequency']:.0%} of {p['n_postings']:,} {ctx['posting_role']} postings (data_jobs, 2023)")
    if ctx.get("resume_role"):
        p = m["role_resumes"][ctx["resume_role"]]
        for s in p["skills"]:
            if s["frequency"] >= 0.15 and ex.info(s["name"])["type"] != "soft":
                add(s["name"], 0.5 * min(1.0, s["frequency"] * 1.4), "role_resumes",
                    f"Listed in {s['frequency']:.0%} of {p['n_resumes']} '{ctx['resume_role']}' resumes (Resume Atlas) - inferred")
    return sorted(reqs.values(), key=lambda r: (-r["importance"], r["name"]))


# --------------------------------------------------------------------------- user profile
def user_profile(parsed: dict, experience_level: str | None = None) -> dict:
    skills = parsed.get("skills", [])
    have = {s["name"] for s in skills}
    applied = {s["name"] for s in skills if s.get("evidence") == "applied"}
    months = parsed.get("total_experience_months") or 0
    years = max(months / 12, float(parsed.get("claimed_years_experience") or 0))
    level = experience_level
    if not level:
        level = "student"
        for th, name in LEVEL_FROM_YEARS:
            if years >= th:
                level = name
    projects = [{"title": p.get("title", ""), "text": " ".join([p.get("title", "")] + p.get("bullets", [])),
                 "technologies": p.get("technologies", [])} for p in parsed.get("projects", []) + parsed.get("experience", [])]
    return {"skills": have, "applied": applied, "listed_only": have - applied, "years": round(years, 1), "level": level,
            "degree": parsed.get("highest_degree"), "projects": projects, "links": parsed.get("links") or {},
            "structure_issues": [], "name": parsed.get("name")}


def coverage(reqs: list[dict], have: set[str]) -> float:
    tot = sum(r["importance"] for r in reqs)
    return sum(r["importance"] for r in reqs if r["name"] in have) / tot if tot else 0.0


# --------------------------------------------------------------------------- gap analysis
def career_gap(parsed: dict, reqs: list[dict], prof: dict, jd: dict | None, structure: dict | None) -> dict:
    have = prof["skills"]
    by_cat: dict[str, dict] = {}
    for r in reqs:
        c = by_cat.setdefault(r["category"], {"category": r["category"], "required_weight": 0.0, "covered_weight": 0.0, "missing": [], "present": []})
        c["required_weight"] += r["importance"]
        if r["name"] in have:
            c["covered_weight"] += r["importance"]
            c["present"].append(r["name"])
        else:
            c["missing"].append(r["name"])
    cats = sorted(({**c, "coverage": round(100 * c["covered_weight"] / c["required_weight"], 1)} for c in by_cat.values()),
                  key=lambda c: -c["required_weight"])
    missing = [r for r in reqs if r["name"] not in have]
    present = [r for r in reqs if r["name"] in have]
    project_gaps = [r for r in present if r["name"] in prof["listed_only"] and r["importance"] >= 0.5]
    exp_gap = None
    if jd and jd.get("min_years_experience"):
        need = jd["min_years_experience"]
        exp_gap = {"required_years": need, "resume_years": prof["years"], "gap_years": round(max(0.0, need - prof["years"]), 1),
                   "message": (f"The role asks for {need:g}+ years; your resume shows about {prof['years']:g}." if prof["years"] < need
                               else "Your dated experience meets the stated requirement.")}
    edu_gap = None
    if jd and jd.get("education_level"):
        need, haveg = DEGREE_RANK.get(jd["education_level"], 3), DEGREE_RANK.get(prof["degree"] or "", 0)
        edu_gap = {"required": jd["education_level"], "resume": prof["degree"], "meets": haveg >= need,
                   "message": "Meets the stated education level." if haveg >= need else
                   f"The job states {jd['education_level'].replace('_', ' ')}; your resume shows {(prof['degree'] or 'none').replace('_', ' ')} (in-progress degrees usually qualify for internships/new-grad roles)."}
    presentation = [c for c in (structure or {}).get("checks", []) if not c["passed"]]
    plan = []
    for r in missing[:3]:
        plan.append({"priority": "high" if r["importance"] >= 0.8 else "medium", "action": f"Build evidence of {r['name']}",
                     "why": r["sources"][0]["detail"]})
    for r in project_gaps[:3]:
        plan.append({"priority": "medium", "action": f"Show {r['name']} in a project or experience bullet",
                     "why": "It is listed in your skills but not demonstrated anywhere in your resume."})
    if exp_gap and exp_gap["gap_years"] > 0:
        plan.append({"priority": "high", "action": "Close the experience gap with internships, freelance or open-source work",
                     "why": exp_gap["message"]})
    for c in presentation[:3]:
        plan.append({"priority": "medium", "action": c["label"], "why": c["detail"]})
    return {"overall_coverage": round(100 * coverage(reqs, have), 1), "categories": cats,
            "missing_skills": missing[:25], "present_skills": present[:40],
            "project_gaps": project_gaps[:10], "experience_gap": exp_gap, "education_gap": edu_gap,
            "presentation_issues": presentation, "action_plan": plan}


# --------------------------------------------------------------------------- project recommendations
def recommend_projects(prof: dict, reqs: list[dict], family: str, top_n: int = 5) -> list[dict]:
    imp = {r["name"]: r for r in reqs}
    missing = {n for n in imp if n not in prof["skills"]}
    eng = get_registry().engine()
    user_texts = [p["text"] for p in prof["projects"] if p["text"].strip()]
    sims = None
    cat = catalog()
    if user_texts and eng.sbert is not None:
        P = eng.embed([f"{p['title']}. {p['overview']}" for p in cat])
        U = eng.embed(user_texts)
        sims = P @ U.T
    base_cov = coverage(reqs, prof["skills"])
    scored = []
    for i, p in enumerate(cat):
        covered = [s for s in p["skills"] if s in missing]
        builds = [s for s in p["skills"] if s in prof["skills"]]
        if not covered:
            continue
        score = sum(imp[s]["importance"] for s in covered) + 0.12 * min(len(builds), 4)
        if family in p["roles"]:
            score += 0.6
        overlap = len(builds) / max(1, len(p["skills"]))
        sim, similar_to = 0.0, None
        if sims is not None:
            j = int(np.argmax(sims[i]))
            sim, similar_to = float(sims[i, j]), prof["projects"][j]["title"] if j < len(prof["projects"]) else None
        if sim > 0.62 or overlap > 0.7:
            score *= 0.45  # too close to something already on the resume
        lvl = prof["level"]
        if p["difficulty"] == "advanced" and lvl in ("student", "entry"):
            score -= 0.25
        if p["difficulty"] == "beginner" and lvl in ("mid", "senior"):
            score -= 0.4
        new_cov = coverage(reqs, prof["skills"] | set(p["skills"]))
        why = (f"Demonstrates {len(covered)} skill{'s' if len(covered) > 1 else ''} your target role asks for that your resume "
               f"doesn't show yet: {', '.join(covered[:5])}.")
        if builds:
            why += f" It builds on what you already have ({', '.join(builds[:4])}), so it is realistic to finish."
        if similar_to and sim > 0.62:
            why += f" Note: it overlaps with your existing '{similar_to}', so it is ranked lower."
        scored.append({**p, "score": round(score, 3), "why_for_you": why, "skills_gained": covered, "builds_on": builds,
                       "evidence": [{"skill": s, "source": imp[s]["sources"][0]["detail"]} for s in covered[:6]],
                       "coverage_before": round(100 * base_cov, 1), "coverage_after": round(100 * new_cov, 1),
                       "similarity_to_existing": round(sim, 3), "ai_generated": False})
    scored.sort(key=lambda x: -x["score"])
    return scored[:top_n]


CUSTOM_SCHEMA = {
    "type": "object",
    "properties": {"projects": {"type": "array", "items": {"type": "object", "properties": {
        "title": {"type": "string"}, "overview": {"type": "string"}, "problem": {"type": "string"}, "value": {"type": "string"},
        "technologies": {"type": "array", "items": {"type": "string"}}, "skills": {"type": "array", "items": {"type": "string"}},
        "difficulty": {"type": "string", "enum": ["beginner", "intermediate", "advanced"]}, "estimated_weeks": {"type": "integer"},
        "key_features": {"type": "array", "items": {"type": "string"}}, "architecture": {"type": "string"},
        "resume_impact": {"type": "string"}, "learn": {"type": "array", "items": {"type": "string"}}},
        "required": ["title", "overview", "problem", "value", "technologies", "skills", "difficulty", "estimated_weeks",
                     "key_features", "architecture", "resume_impact", "learn"], "additionalProperties": False}}},
    "required": ["projects"], "additionalProperties": False,
}


def custom_projects(prof: dict, reqs: list[dict], role: str, company: str | None) -> tuple[list[dict], dict | None]:
    """Optional LLM-generated ideas grounded in the measured gap. Returned separately and labelled ai_generated."""
    provider = get_provider()
    if not provider.is_generative:
        return [], None
    missing = [r["name"] for r in reqs if r["name"] not in prof["skills"]][:12]
    prompt = (f"Target role: {role}. Target company: {company or 'not specified'}. Candidate level: {prof['level']}.\n"
              f"Skills the candidate already has: {', '.join(sorted(prof['skills'])[:40])}.\n"
              f"Existing projects: {'; '.join(p['title'] for p in prof['projects'][:8])}.\n"
              f"Missing skills, most important first: {', '.join(missing)}.\n\n"
              "Propose 2 original portfolio projects that would demonstrate several of the missing skills, building on skills the "
              "candidate already has, and that do NOT repeat the existing projects. Be specific and realistic for the candidate's level. "
              "Do not claim anything about the company's internal hiring process.")
    try:
        out = provider.generate_json("You are a pragmatic senior engineer and career mentor.", prompt, CUSTOM_SCHEMA, max_tokens=8000)
        projs = [{**p, "id": f"ai-{i}", "ai_generated": True, "roles": [], "skills_gained": [s for s in p["skills"] if s in missing]}
                 for i, p in enumerate(out.get("projects", [])[:2])]
        return projs, provider.info()
    except LLMError:
        return [], None


# --------------------------------------------------------------------------- roadmap
def build_roadmap(prof: dict, reqs: list[dict], gap: dict, projects: list[dict], family: str, jd: dict | None) -> list[dict]:
    items: list[dict] = []

    def add(title, category, priority, reason, evidence=None):
        items.append({"title": title, "category": category, "priority": priority, "reason": reason, "evidence": evidence})

    missing = [r for r in reqs if r["name"] not in prof["skills"]]
    for r in missing[:14]:
        pr = "high" if r["importance"] >= 0.8 else "medium" if r["importance"] >= 0.5 else "optional"
        tag = "Actual requirement" if r["actual"] else "Market signal"
        add(f"Learn {r['name']}", "skill", pr, f"{tag}: {r['sources'][0]['detail']}.", "; ".join(s["detail"] for s in r["sources"][1:3]) or None)
    for i, p in enumerate(projects[:3]):
        add(f"Build: {p['title']}", "project", ["high", "medium", "optional"][i], p["why_for_you"],
            f"Estimated requirement coverage {p.get('coverage_before', '?')}% -> {p.get('coverage_after', '?')}%")
    miss_names = {r["name"] for r in missing}
    certs = []
    for c in kb()["certifications"]:
        hit = [s for s in c["skills"] if s in miss_names]
        if hit and (family in c["roles"] or len(hit) >= 2):
            certs.append((len(hit), c, hit))
    for n, c, hit in sorted(certs, key=lambda t: -t[0])[:3]:
        add(f"Consider certification: {c['name']}", "certification", "medium" if n >= 2 else "optional",
            f"Covers {', '.join(hit)} ({c['provider']}, {c['level']}). Optional: projects usually carry more weight than certificates for engineering roles.")
    explore = [r for r in missing if 0.25 <= r["importance"] < 0.5][:5]
    for r in explore:
        add(f"Explore {r['name']}", "technology", "optional", r["sources"][0]["detail"])
    if gap.get("experience_gap") and gap["experience_gap"]["gap_years"] > 0:
        add("Gain practical experience (internship, freelance, open source)", "experience", "high", gap["experience_gap"]["message"])
    for r in gap.get("project_gaps", [])[:4]:
        add(f"Demonstrate {r['name']} in a project bullet", "resume", "medium",
            "Listed in your skills but never shown in context; ATS and recruiters weigh demonstrated skills more.")
    for c in gap.get("presentation_issues", [])[:4]:
        add(f"Resume: {c['label']}", "resume", "high" if c["key"] in ("contact", "skills", "experience") else "medium", c["detail"])
    links = prof.get("links") or {}
    if not links.get("github"):
        add("Add a GitHub profile with pinned, documented repositories", "portfolio", "high",
            "Your resume has no GitHub link; for engineering roles it is the main evidence reviewers check.")
    else:
        add("Polish your top 3 repositories (README, screenshots, setup steps, tests)", "portfolio", "medium",
            "Reviewers skim READMEs; clear docs and tests make projects credible.")
    if not links.get("portfolio"):
        add("Deploy live demos for your best projects", "portfolio", "optional", "A working link lets reviewers try your work in seconds.")
    for t in kb()["interview_topics"].get(family, [])[:5]:
        add(f"Interview prep: {t}", "interview", "medium", f"Common interview area for {family} roles.")
    order = {"high": 0, "medium": 1, "optional": 2}
    items.sort(key=lambda x: order[x["priority"]])
    for i, it in enumerate(items):
        it["position"] = i
    return items


# --------------------------------------------------------------------------- orchestrators
def prepare(parsed: dict, role: str, company: str | None, jd_text: str | None, experience_level: str | None) -> dict:
    jd = parse_job_description(jd_text, vectorizer=get_registry().tfidf).to_dict() if jd_text and len(jd_text.split()) >= 15 else None
    ctx = market_context(role or (jd or {}).get("title"), company)
    reqs = build_requirements(jd, ctx)
    prof = user_profile(parsed, experience_level)
    return {"jd": jd, "ctx": ctx, "reqs": reqs, "prof": prof, "family": role_family(role or (jd or {}).get("title"))}


def provenance(ctx: dict, jd: dict | None) -> dict:
    m = market()
    return {"job_description": bool(jd), "company": ctx["company"], "company_postings_role": ctx.get("company_role"),
            "posting_role": ctx.get("posting_role"), "resume_role": ctx.get("resume_role"), "notes": ctx["notes"],
            "sources": m.get("sources", {}), "careers_page": kb()["companies"].get(ctx["company"] or "", {}).get("careers_url"),
            "disclaimer": ("Actual requirements come only from the job description you provide. Market percentages are from public "
                           "2023 postings and are inferred signals. This tool does not know any company's internal ATS or hiring criteria.")}


def serialize_profile(prof: dict) -> dict:
    return {**prof, "skills": sorted(prof["skills"]), "applied": sorted(prof["applied"]), "listed_only": sorted(prof["listed_only"]),
            "projects": [{"title": p["title"], "technologies": p["technologies"]} for p in prof["projects"]]}
