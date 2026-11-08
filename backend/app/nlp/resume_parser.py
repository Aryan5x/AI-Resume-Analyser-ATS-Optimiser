"""
Rule + NER based resume structuring.

Turns raw resume text into: contact details, sections, education, experience
(with date ranges and durations), projects, certifications, achievements and
skills. Works on well-formatted resumes (headings, bullets) and degrades
gracefully on flattened text (no headings) by falling back to whole-text rules.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from app.nlp.preprocess import normalize_unicode
from app.nlp.skills import get_nlp, get_skill_extractor

SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "professional profile", "objective", "career objective",
                "about me", "about", "career summary", "personal statement"],
    "experience": ["experience", "work experience", "professional experience", "employment history", "work history",
                   "internships", "internship", "internship experience", "employment", "relevant experience"],
    "education": ["education", "academic background", "academics", "educational qualifications", "academic qualifications",
                  "education and training", "academic details"],
    "projects": ["projects", "personal projects", "academic projects", "key projects", "project experience", "selected projects"],
    "skills": ["skills", "technical skills", "skills & awards", "skills and awards", "core competencies", "technologies",
               "tech stack", "skills and abilities", "key skills", "skill set", "skills & tools", "technical proficiencies",
               "areas of expertise", "competencies", "highlights", "skill highlights"],
    "certifications": ["certifications", "certificates", "licenses", "licenses & certifications", "courses",
                       "certifications & courses", "training", "certification"],
    "achievements": ["achievements", "awards", "honors", "accomplishments", "awards & achievements", "honors & awards",
                     "awards and achievements", "accomplishments, honors, and activities"],
    "leadership": ["leadership", "activities", "extracurricular", "extracurricular activities", "leadership & activities",
                   "volunteer", "volunteering", "positions of responsibility", "leadership and activities", "volunteer experience"],
    "publications": ["publications", "research", "research experience", "papers"],
    "languages": ["languages known", "spoken languages"],
}
_HEADING_LOOKUP = {a: k for k, v in SECTION_ALIASES.items() for a in v}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\d)(\+?\d{1,3}[\s-]?)?(\(?\d{3,5}\)?[\s-]?)\d{3,5}[\s-]?\d{3,5}(?!\d)")
LINKEDIN = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w\-%]+/?", re.I)
GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w\-]+/?", re.I)
URL = re.compile(r"(?:https?://|www\.)[\w./\-%?=&#]+", re.I)

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DATE = rf"(?:{_MON}\.?\s*,?\s*\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}})"
DATE_RANGE = re.compile(rf"({_DATE})\s*(?:-|–|to|until|&)\s*({_DATE}|present|current|now|ongoing|till date|today)", re.I)
SINGLE_DATE = re.compile(rf"\b{_DATE}\b", re.I)
GPA = re.compile(r"\b(c?gpa|cpi|sgpa)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*(?:/\s*(\d{1,2}(?:\.\d{1,2})?))?", re.I)
PERCENT = re.compile(r"(\d{2}(?:\.\d{1,2})?)\s*%")
YEARS_CLAIM = re.compile(r"(\d{1,2})\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|industry\s+|work\s+)?experience", re.I)
BULLET_START = re.compile(r"^\s*(?:•|-|\*|–|>|o\s|\d+[.)]\s)")
INSTITUTION = re.compile(r"\b(university|institute|college|school|academy|iit|nit|iiit|polytechnic|vidyalaya)\b", re.I)


@dataclass
class ResumeEntry:
    title: str = ""
    organization: str = ""
    start: str | None = None
    end: str | None = None
    duration_months: int | None = None
    bullets: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
    raw: str = ""


@dataclass
class EducationEntry:
    institution: str = ""
    degree: str = ""
    level: str | None = None
    field_of_study: str | None = None
    start: str | None = None
    end: str | None = None
    gpa: str | None = None
    raw: str = ""


@dataclass
class ParsedResume:
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    links: dict = field(default_factory=dict)
    headline: str | None = None
    summary: str = ""
    sections_found: list[str] = field(default_factory=list)
    section_text: dict = field(default_factory=dict)
    education: list[EducationEntry] = field(default_factory=list)
    experience: list[ResumeEntry] = field(default_factory=list)
    projects: list[ResumeEntry] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    achievements: list[str] = field(default_factory=list)
    leadership: list[str] = field(default_factory=list)
    skills: list[dict] = field(default_factory=list)
    skills_by_category: dict = field(default_factory=dict)
    total_experience_months: int = 0
    claimed_years_experience: int | None = None
    highest_degree: str | None = None
    bullets: list[str] = field(default_factory=list)
    word_count: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------- dates
def _parse_date(s: str, is_end: bool = False) -> date | None:
    s = s.strip().lower()
    if s in {"present", "current", "now", "ongoing", "till date", "today"}:
        return date.today()
    m = re.match(rf"({_MON})\.?\s*,?\s*(\d{{4}})", s)
    if m:
        return date(int(m.group(2)), _MONTHS[m.group(1)[:3]], 1)
    m = re.match(r"(\d{1,2})/(\d{4})", s)
    if m and 1 <= int(m.group(1)) <= 12:
        return date(int(m.group(2)), int(m.group(1)), 1)
    m = re.match(r"(\d{4})", s)
    if m:
        return date(int(m.group(1)), 12 if is_end else 1, 1)
    return None


def months_between(start: str, end: str) -> int | None:
    a, b = _parse_date(start), _parse_date(end, is_end=True)
    if not a or not b or b < a:
        return None
    months = (b.year - a.year) * 12 + (b.month - a.month)
    return min(max(months, 1), 600)


def merged_months(ranges: list[tuple[date, date]]) -> int:
    """Total months covered by possibly overlapping date ranges."""
    if not ranges:
        return 0
    ranges = sorted(ranges)
    total, (cs, ce) = 0, ranges[0]
    for s, e in ranges[1:]:
        if s <= ce:
            ce = max(ce, e)
        else:
            total += (ce.year - cs.year) * 12 + ce.month - cs.month
            cs, ce = s, e
    total += (ce.year - cs.year) * 12 + ce.month - cs.month
    return max(total, 0)


# ---------------------------------------------------------------------------- sections
def detect_heading(line: str) -> str | None:
    raw = line.strip()
    if not raw or len(raw) > 48:
        return None
    clean = re.sub(r"[:\-–|_=*#]+$", "", raw).strip().lower()
    clean = re.sub(r"\s+", " ", clean)
    if clean in _HEADING_LOOKUP:
        return _HEADING_LOOKUP[clean]
    words = clean.split()
    if 1 <= len(words) <= 4 and (raw.isupper() or raw.istitle()):
        for alias, key in _HEADING_LOOKUP.items():
            if clean.startswith(alias + " ") or clean.endswith(" " + alias):
                return key
    return None


def split_sections(text: str) -> tuple[dict[str, str], list[tuple[str, int, int]], str]:
    """Return ({section: text}, [(section, start, end)], header_text_before_first_section)."""
    lines = text.split("\n")
    offsets, pos = [], 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln) + 1
    marks = [(i, detect_heading(ln)) for i, ln in enumerate(lines)]
    marks = [(i, k) for i, k in marks if k]
    if not marks:
        return {}, [], text
    sections: dict[str, str] = {}
    spans = []
    header = "\n".join(lines[: marks[0][0]])
    for n, (i, key) in enumerate(marks):
        j = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        body = "\n".join(lines[i + 1: j]).strip()
        sections[key] = (sections.get(key, "") + "\n" + body).strip()
        spans.append((key, offsets[i], offsets[j] if j < len(lines) else len(text)))
    return sections, spans, header


# ---------------------------------------------------------------------------- entries
def _is_bullet(line: str) -> bool:
    if BULLET_START.match(line):
        return True
    if DATE_RANGE.search(line):  # "Company | Role | May 2025 - Aug 2025" is a header, not a bullet
        return False
    return len(line.split()) >= 14


def _is_continuation(prev: str, line: str) -> bool:
    """A wrapped line that continues the previous bullet rather than starting a new entry."""
    if not prev or prev[-1] in ".!?" or DATE_RANGE.search(line) or SINGLE_DATE.fullmatch(line.strip()):
        return False
    if prev[-1] in ",;:&-/" or prev.split()[-1].lower() in {"and", "or", "of", "the", "to", "with", "for", "in", "a", "an"}:
        return True
    return line[:1].islower() or line[:1] in ",;)&" or line.rstrip().endswith((".", ",")) or len(line.split()) >= 7


def _strip_bullet(line: str) -> str:
    return BULLET_START.sub("", line).strip()


def parse_entries(block: str) -> list[ResumeEntry]:
    entries: list[ResumeEntry] = []
    cur: ResumeEntry | None = None
    header: list[str] = []

    def flush():
        nonlocal cur, header
        if cur is not None:
            entries.append(cur)
        cur, header = None, []

    for line in [ln.strip() for ln in block.split("\n") if ln.strip()]:
        if _is_bullet(line):
            if cur is None:
                cur = _entry_from_header(header or [""])
            text = _strip_bullet(line)
            # continuation of a wrapped bullet line
            if cur.bullets and not BULLET_START.match(line) and _is_continuation(cur.bullets[-1], line):
                cur.bullets[-1] += " " + text
            else:
                cur.bullets.append(text)
        else:
            if cur is not None and cur.bullets:
                # wrapped bullet continuation (starts lowercase) vs new entry header
                if _is_continuation(cur.bullets[-1], line) or line.lower().startswith("tech:"):
                    if line.lower().startswith("tech:"):
                        cur.raw += "\n" + line
                    else:
                        cur.bullets[-1] += " " + line
                    continue
                flush()
            if cur is not None and not cur.bullets:
                header.append(line)
                cur = _entry_from_header(header)
            else:
                header.append(line)
                cur = _entry_from_header(header)
    flush()
    ex = get_skill_extractor()
    for e in entries:
        e.raw = (e.raw + "\n" + "\n".join(e.bullets)).strip()
        e.technologies = [m.name for m in ex.extract(e.title + "\n" + e.raw) if m.type == "technical"][:15]
    return [e for e in entries if e.title or e.bullets]


def _entry_from_header(header: list[str]) -> ResumeEntry:
    joined = " | ".join(h for h in header if h)
    e = ResumeEntry(raw=joined)
    m = DATE_RANGE.search(joined)
    if m:
        e.start, e.end = m.group(1), m.group(2)
        e.duration_months = months_between(e.start, e.end)
        joined_wo = (joined[: m.start()] + joined[m.end():]).strip(" |,-")
    else:
        sd = SINGLE_DATE.search(joined)
        if sd:
            e.end = sd.group(0)
        joined_wo = SINGLE_DATE.sub("", joined).strip(" |,-") if sd else joined
    parts = [p.strip(" -–|,") for p in re.split(r"\s*\|\s*|\s{3,}| – | - | at ", joined_wo) if p.strip(" -–|,")]
    if parts:
        e.title = parts[0][:120]
        if len(parts) > 1:
            e.organization = parts[1][:120]
    return e


def parse_education(block: str, whole_text: str) -> list[EducationEntry]:
    tax = get_skill_extractor().taxonomy
    levels, fields = tax["degree_levels"], tax["fields_of_study"]
    lines = [ln.strip(" •-") for ln in block.split("\n") if ln.strip()] if block else []
    if not lines:  # flattened resume: scan whole text for degree mentions
        lines = [s for s in re.split(r"(?<=[.;])\s+|\n", whole_text) if _degree_level(s, levels)][:4]
    entries: list[EducationEntry] = []
    cur: EducationEntry | None = None
    for ln in lines:
        is_inst = bool(INSTITUTION.search(ln))
        lvl = _degree_level(ln, levels)
        if is_inst and (cur is None or cur.institution or cur.level):
            if cur:
                entries.append(cur)
            cur = EducationEntry(institution=_clean_inst(ln), raw=ln)
        elif cur is None:
            cur = EducationEntry(raw=ln)
        else:
            cur.raw += " | " + ln
        if lvl and not cur.level:
            cur.level, cur.degree = lvl, ln[:150]
        f = _field(ln, fields)
        if f and not cur.field_of_study:
            cur.field_of_study = f
        dr = DATE_RANGE.search(ln)
        if dr:
            cur.start, cur.end = dr.group(1), dr.group(2)
        elif not cur.end and (sd := SINGLE_DATE.search(ln)):
            cur.end = sd.group(0)
        g = GPA.search(ln)
        if g:
            cur.gpa = g.group(2) + (f"/{g.group(3)}" if g.group(3) else "")
        elif (p := PERCENT.search(ln)) and not cur.gpa:
            cur.gpa = p.group(1) + "%"
    if cur:
        entries.append(cur)
    return [e for e in entries if e.institution or e.level][:6]


def _clean_inst(line: str) -> str:
    line = DATE_RANGE.sub("", line)
    return re.split(r"\s{3,}|\s\|\s", line)[0].strip(" ,|-")[:150]


def _degree_level(text: str, levels: dict) -> str | None:
    t = " " + text.lower() + " "
    for lvl in ["phd", "masters", "bachelors", "associate", "high_school"]:
        for cue in levels[lvl]:
            if re.search(r"(?<![a-z])" + re.escape(cue) + r"(?![a-z])", t):
                return lvl
    return None


def _field(text: str, fields: dict) -> str | None:
    t = text.lower()
    for key, cues in fields.items():
        if any(re.search(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", t) for c in cues):
            return key
    return None


DEGREE_RANK = {"high_school": 1, "associate": 2, "bachelors": 3, "masters": 4, "phd": 5}


# ---------------------------------------------------------------------------- top level
def _contact(text: str, header: str) -> dict:
    head = header if header.strip() else text[:600]
    out = {"email": None, "phone": None, "links": {}}
    if (m := EMAIL.search(text)):
        out["email"] = m.group(0)
    for m in PHONE.finditer(head if PHONE.search(head) else text[:1500]):
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13 and not re.match(r"^(19|20)\d{2}(19|20)\d{2}$", digits):
            out["phone"] = m.group(0).strip()
            break
    if (m := LINKEDIN.search(text)):
        out["links"]["linkedin"] = m.group(0)
    if (m := GITHUB.search(text)):
        out["links"]["github"] = m.group(0)
    others = [u for u in URL.findall(text) if "linkedin" not in u.lower() and "github" not in u.lower()]
    if others:
        out["links"]["portfolio"] = others[0]
    return out


def _name(header: str, text: str) -> str | None:
    for ln in [ln.strip() for ln in (header or text[:300]).split("\n") if ln.strip()][:3]:
        cand = re.sub(r"\s+", " ", ln)
        words = cand.split()
        if 2 <= len(words) <= 4 and len(cand) <= 40 and not any(ch.isdigit() for ch in cand) \
                and "@" not in cand and not detect_heading(cand) and all(w[0].isalpha() for w in words):
            if all(w[0].isupper() for w in words):
                return cand.title() if cand.isupper() else cand
    nlp = get_nlp()
    if "ner" in nlp.pipe_names:
        for ent in nlp(text[:300]).ents:
            if ent.label_ == "PERSON" and 2 <= len(ent.text.split()) <= 4:
                return ent.text
    return None


_PLACES = re.compile(r"\b(india|usa|united states|uk|united kingdom|canada|germany|singapore|australia|remote|"
                     r"delhi|new delhi|noida|gurgaon|gurugram|bangalore|bengaluru|mumbai|pune|hyderabad|chennai|kolkata|"
                     r"uttar pradesh|maharashtra|karnataka|california|new york|london|texas|washington)\b", re.I)


def _location(header: str) -> str | None:
    for ln in header.split(chr(10))[:6]:
        for seg in re.split(r"[|•·]", ln):
            seg = seg.strip(" ,")
            if seg and "@" not in seg and not re.search(r"\d|\.com|/", seg) and len(seg.split()) <= 4 and _PLACES.search(seg):
                return seg
    nlp = get_nlp()
    if not header.strip() or "ner" not in nlp.pipe_names:
        return None
    gpes = [e.text for e in nlp(header[:400]).ents if e.label_ == "GPE"]
    return ", ".join(dict.fromkeys(gpes[:2])) or None


def _list_items(block: str) -> list[str]:
    items = []
    for ln in block.split("\n"):
        t = _strip_bullet(ln.strip())
        if len(t) > 2:
            items.append(t)
    return items[:30]


def parse_resume(text: str) -> ParsedResume:
    text = normalize_unicode(text)
    sections, spans, header = split_sections(text)
    r = ParsedResume(word_count=len(text.split()))
    c = _contact(text, header)
    r.email, r.phone, r.links = c["email"], c["phone"], c["links"]
    r.name = _name(header, text)
    r.location = _location(header)
    hl = [ln.strip() for ln in header.split("\n") if ln.strip()]
    if len(hl) >= 2 and not EMAIL.search(hl[1]) and len(hl[1]) < 120:
        r.headline = hl[1]
    r.sections_found = list(sections)
    r.section_text = sections
    r.summary = sections.get("summary", "")[:1500]

    if sections.get("experience"):
        r.experience = parse_entries(sections["experience"])
    if sections.get("projects"):
        r.projects = parse_entries(sections["projects"])
    r.education = parse_education(sections.get("education", ""), text)
    r.certifications = _list_items(sections.get("certifications", ""))
    r.achievements = _list_items(sections.get("achievements", ""))
    r.leadership = _list_items(sections.get("leadership", ""))

    ex = get_skill_extractor()
    matches = ex.extract(text, section_spans=spans)
    r.skills = [m.to_dict() for m in matches]
    r.skills_by_category = ex.group_by_category(matches)

    ranges = []
    for e in r.experience:
        if e.start and e.end:
            a, b = _parse_date(e.start), _parse_date(e.end, is_end=True)
            if a and b and b >= a:
                ranges.append((a, b))
    if not ranges and not sections:  # flattened text: use every date range in the document
        for m in DATE_RANGE.finditer(text):
            a, b = _parse_date(m.group(1)), _parse_date(m.group(2), is_end=True)
            if a and b and b >= a and (b - a).days < 365 * 45:
                ranges.append((a, b))
    r.total_experience_months = merged_months(ranges)
    if (m := YEARS_CLAIM.search(text)):
        r.claimed_years_experience = int(m.group(1))

    levels = [e.level for e in r.education if e.level]
    r.highest_degree = max(levels, key=lambda x: DEGREE_RANK[x]) if levels else None
    r.bullets = [b for e in r.experience + r.projects for b in e.bullets]
    if not sections:
        r.warnings.append("No section headings were detected; structure-based checks are approximate.")
    if not r.email:
        r.warnings.append("No e-mail address found.")
    return r
