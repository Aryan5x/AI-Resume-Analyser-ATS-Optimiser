"""
Job-description analysis.

Extracts title, required vs preferred skills, experience and education
requirements, responsibilities and keywords. Required/preferred is decided per
sentence: the section it sits in ("Requirements", "Nice to have", ...) gives a
default, explicit cue words ("must", "a plus", "preferred") override it.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from app.nlp.keywords import extract_keywords
from app.nlp.preprocess import normalize_unicode, split_sentences
from app.nlp.skills import get_skill_extractor

JD_SECTIONS = {
    "responsibilities": ["responsibilities", "key responsibilities", "what you'll do", "what you will do", "duties",
                         "the role", "your role", "role overview", "about the role", "day to day", "job responsibilities",
                         "what you will be doing", "role and responsibilities", "your impact", "job description"],
    "required": ["requirements", "required qualifications", "minimum qualifications", "basic qualifications",
                 "qualifications", "must have", "must haves", "required skills", "what you'll need", "what you need",
                 "what we're looking for", "what we are looking for", "who you are", "skills required", "you have",
                 "skills", "required experience", "eligibility", "technical skills", "key skills", "requirements and skills"],
    "preferred": ["preferred qualifications", "nice to have", "nice-to-have", "bonus", "bonus points", "preferred skills",
                  "desired skills", "good to have", "pluses", "additional qualifications", "preferred", "desirable",
                  "preferred experience", "it's a plus", "extra credit"],
    "other": ["benefits", "about us", "perks", "what we offer", "about the company", "who we are", "equal opportunity",
              "compensation", "why join us", "our culture", "location", "salary"],
}
_JD_LOOKUP = {a: k for k, v in JD_SECTIONS.items() for a in v}

PREFERRED_CUE = re.compile(r"\b(preferred|nice[- ]to[- ]have|a plus|is a plus|are a plus|bonus|desirable|good to have|"
                           r"ideally|optional|advantageous|would be great|added advantage|plus if)\b", re.I)
REQUIRED_CUE = re.compile(r"\b(must|required|requires|minimum|at least|mandatory|essential|need to have|strong|"
                          r"proficien\w*|expert\w*|solid|hands-on|demonstrated|proven)\b", re.I)
YEARS = [
    re.compile(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.I),
    re.compile(r"(?:at least|minimum(?: of)?|min\.?)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d{1,2})\s*\+\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d{1,2})\s*(?:or more|plus)\s*(?:years?|yrs?)", re.I),
    re.compile(r"(\d{1,2})\s*(?:years?|yrs?)\s*(?:of\s+)?(?:\w+\s+){0,3}experience", re.I),
]
# "Collaborate with frontend engineers" names teammates, not a requirement for the candidate
COLLAB = re.compile(r"\b(collaborat\w*|work(?:ing)?\s+(?:closely\s+)?with|partner(?:ing)?\s+with|alongside|together with|support(?:ing)?)\b"
                    r"[^.]{0,80}?\b(engineers?|teams?|designers?|developers?|scientists?|analysts?|stakeholders?|counterparts?)\b", re.I)
ROLE_SKILLS = {"Frontend Development", "Backend Development", "Full-Stack Development", "Web Development", "UI/UX Design",
               "Data Engineering", "Data Analysis", "Mobile Development", "Machine Learning", "Cybersecurity"}
ENTRY_LEVEL = re.compile(r"\b(entry[- ]level|fresher|freshers|new grad|graduate program|no experience required|0\s*-\s*1 years?|intern(ship)?)\b", re.I)
TITLE_LINE = re.compile(r"(?:^|\n|\.\s)\s*(?:job\s*title|position|role|title|designation)\s*:\s*([^\n]+)", re.I)
ROLE_WORDS = r"(engineer|developer|scientist|analyst|manager|architect|designer|consultant|specialist|administrator|intern|lead|programmer|associate|director|officer|coordinator|technician|executive|accountant|recruiter)"
TITLE_PHRASE = re.compile(r"\b((?:Senior |Sr\. |Junior |Jr\. |Lead |Staff |Principal |Associate )?(?:[A-Z][\w/+#.\-]*\s){1,4}"
                          r"(?:Engineer|Developer|Scientist|Analyst|Manager|Architect|Designer|Consultant|Specialist|"
                          r"Administrator|Intern|Programmer|Director|Officer|Coordinator|Technician|Accountant|Recruiter))s?\b")
ACTION_START = re.compile(r"^(design|develop|build|implement|maintain|lead|own|collaborate|work|create|manage|write|"
                          r"analy[sz]e|support|drive|deliver|partner|deploy|optimi[sz]e|test|research|mentor|define|"
                          r"architect|monitor|automate|improve|coordinate|ensure|participate|contribute|translate|perform)\w*\b", re.I)


@dataclass
class JDSkill:
    name: str
    category: str
    category_label: str
    type: str
    importance: str  # required | preferred
    mentions: int = 1
    weight: float = 1.0


@dataclass
class ParsedJD:
    title: str | None = None
    company: str | None = None
    required_skills: list[dict] = field(default_factory=list)
    preferred_skills: list[dict] = field(default_factory=list)
    soft_skills: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    min_years_experience: float | None = None
    max_years_experience: float | None = None
    seniority: str | None = None
    education_level: str | None = None
    education_fields: list[str] = field(default_factory=list)
    education_required: bool = False
    responsibilities: list[str] = field(default_factory=list)
    qualifications: list[str] = field(default_factory=list)
    keywords: list[dict] = field(default_factory=list)
    sections_found: list[str] = field(default_factory=list)
    word_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def required_names(self) -> list[str]:
        return [s["name"] for s in self.required_skills]

    @property
    def preferred_names(self) -> list[str]:
        return [s["name"] for s in self.preferred_skills]


def _heading(line: str) -> str | None:
    clean = re.sub(r"[:\-–|*#]+$", "", line.strip()).strip().lower()
    if not clean or len(clean) > 45:
        return None
    if clean in _JD_LOOKUP:
        return _JD_LOOKUP[clean]
    for alias, key in _JD_LOOKUP.items():
        if len(alias) > 6 and clean.startswith(alias) and len(clean.split()) <= 6:
            return key
    return None


def _label_sentences(text: str) -> list[tuple[str, str]]:
    """[(sentence, section)] where section in {responsibilities, required, preferred, other, general}."""
    out, section = [], "general"
    for line in text.split("\n"):
        h = _heading(line)
        if h:
            section = h
            continue
        # inline heading: "Requirements: Python, SQL"
        m = re.match(r"^\s*([A-Za-z' \-]{3,40}):\s*(.+)$", line)
        if m and _heading(m.group(1)):
            for s in split_sentences(m.group(2)):
                out.append((s, _heading(m.group(1))))
            continue
        for s in split_sentences(line):
            out.append((s, section))
    return out


def _title(text: str) -> str | None:
    if (m := TITLE_LINE.search(text)):
        cand = re.split(r"\s{2,}|location|\||work mode|hire type", m.group(1), flags=re.I)[0].strip(" .,-")
        if 1 <= len(cand.split()) <= 10:
            return cand[:100]
    first = [ln.strip() for ln in text.split("\n") if ln.strip()][:3]
    for ln in first:
        if len(ln.split()) <= 10 and re.search(rf"\b{ROLE_WORDS}s?\b", ln, re.I) and not ln.endswith(".") \
                and not re.match(r"^(why|about|who|what|we|our|join)\b", ln, re.I):
            return ln.strip(" .,-:")[:100]
    if (m := TITLE_PHRASE.search(text[:1500])):
        return m.group(1).strip()[:100]
    return None


def _years(sentences: list[tuple[str, str]]) -> tuple[float | None, float | None]:
    ordered = [s for s, sec in sentences if sec in ("required", "general")] + [s for s, sec in sentences if sec not in ("required", "general")]
    for s in ordered:
        for i, pat in enumerate(YEARS):
            m = pat.search(s)
            if m:
                lo = float(m.group(1))
                hi = float(m.group(2)) if i == 0 and m.lastindex and m.lastindex >= 2 else None
                if lo <= 25:
                    return lo, hi
    return None, None


def parse_job_description(text: str, vectorizer=None) -> ParsedJD:
    text = normalize_unicode(text)
    jd = ParsedJD(word_count=len(text.split()))
    sentences = _label_sentences(text)
    jd.sections_found = sorted({sec for _, sec in sentences if sec != "general"})
    jd.title = _title(text)

    ex = get_skill_extractor()
    tax = ex.taxonomy
    agg: dict[str, JDSkill] = {}
    for sent, sec in sentences:
        if sec == "other":
            continue
        matches = ex.extract(sent)
        if not matches:
            continue
        if PREFERRED_CUE.search(sent):
            imp = "preferred"
        elif sec == "preferred":
            imp = "required" if re.search(r"\b(must|required|mandatory)\b", sent, re.I) else "preferred"
        else:
            imp = "required"
        boost = 1.3 if REQUIRED_CUE.search(sent) else 1.0
        collab = COLLAB.search(sent)
        for m in matches:
            if collab and m.name in ROLE_SKILLS and m.name.split()[0].lower() in collab.group(0).lower():
                continue  # role of a teammate ("work with data engineers"), not a skill the candidate needs
            cur = agg.get(m.name)
            if cur is None:
                agg[m.name] = JDSkill(m.name, m.category, m.category_label, m.type, imp, 1, boost)
            else:
                cur.mentions += 1
                cur.weight = max(cur.weight, boost)
                if imp == "required":
                    cur.importance = "required"
    if jd.title:
        for m in ex.extract(jd.title):
            if m.name in agg:
                agg[m.name].weight += 0.5
                agg[m.name].importance = "required"

    for s in agg.values():
        s.weight = round(s.weight + 0.15 * min(s.mentions - 1, 4), 2)
        d = asdict(s)
        if s.type == "soft":
            jd.soft_skills.append(s.name)
        elif s.type == "certification":
            jd.certifications.append(s.name)
            (jd.required_skills if s.importance == "required" else jd.preferred_skills).append(d)
        else:
            (jd.required_skills if s.importance == "required" else jd.preferred_skills).append(d)
    jd.required_skills.sort(key=lambda d: -d["weight"])
    jd.preferred_skills.sort(key=lambda d: -d["weight"])

    jd.min_years_experience, jd.max_years_experience = _years(sentences)
    low = text.lower()
    if jd.min_years_experience is None and ENTRY_LEVEL.search(text):
        jd.min_years_experience = 0.0
    t = (jd.title or "").lower()
    jd.seniority = ("senior" if re.search(r"\b(senior|sr\.?|lead|staff|principal)\b", t) else
                    "junior" if re.search(r"\b(junior|jr\.?|intern|graduate|entry)\b", t) or jd.min_years_experience == 0 else
                    "mid" if jd.min_years_experience else None)

    levels = tax["degree_levels"]
    found_levels = []
    for lvl in ["phd", "masters", "bachelors", "associate"]:
        if any(re.search(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", low) for c in levels[lvl]):
            found_levels.append(lvl)
    if re.search(r"\b(degree|graduate)\b", low) and not found_levels:
        found_levels.append("bachelors")
    if found_levels:
        # the minimum level mentioned is the requirement ("Bachelor's required, Master's preferred")
        rank = {"associate": 2, "bachelors": 3, "masters": 4, "phd": 5}
        jd.education_level = min(found_levels, key=lambda x: rank[x])
        jd.education_required = not re.search(r"or equivalent (practical |work )?experience", low)
    for key, cues in tax["fields_of_study"].items():
        if key == "science":
            continue
        if any(re.search(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", low) for c in cues if len(c) > 3):
            jd.education_fields.append(key)

    jd.responsibilities = [s for s, sec in sentences if sec == "responsibilities"][:25]
    if not jd.responsibilities:
        jd.responsibilities = [s for s, sec in sentences if ACTION_START.match(s) and sec != "other"][:20]
    jd.qualifications = [s for s, sec in sentences if sec in ("required", "preferred")][:25]
    jd.keywords = extract_keywords(text, vectorizer, top_n=25)
    return jd


def summarize_skill_counts(parsed: list[ParsedJD]) -> Counter:
    c: Counter = Counter()
    for p in parsed:
        c.update(set(p.required_names + p.preferred_names))
    return c
