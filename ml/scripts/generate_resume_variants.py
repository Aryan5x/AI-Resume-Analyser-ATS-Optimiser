"""
Generate the synthetic resume-variant dataset.

Input : ml/scripts/resume_profiles.py (facts from 4 real resumes, pseudonymized)
Output: ml/datasets/synthetic/resumes/<id>.{pdf,docx,txt}
        ml/datasets/synthetic/manifest.csv

Variant types (per profile):
  baseline            source structure and phrasing
  improved            strong phrasing, general summary, ATS-friendly order
  tailored_<role>     improved + reordered/filtered toward one target role
  weak_verbs          (degraded) vague/passive phrasing of the same facts
  no_skills           (degraded) skills section removed
  keyword_stuffed     (degraded) repeated buzzwords/keyword block appended
  unstructured        (degraded) no headings, one text blob, no contact line
  sparse              (degraded) summary + education only

These files are SYNTHETIC. They are used for (a) demos and parser tests and
(b) a robustness check of the ATS scorer (does it rank tailored > improved >
degraded?). They are never mixed into the training data of any model.

Run:  python ml/scripts/generate_resume_variants.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resume_profiles import PROFILES  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ml" / "datasets" / "synthetic"
RES = OUT / "resumes"

# Expected quality tier (used only as an ordinal sanity check, not as a training label)
TIER = {"tailored": 3, "improved": 2, "baseline": 2, "weak_verbs": 1, "no_skills": 1,
        "keyword_stuffed": 1, "unstructured": 0, "sparse": 0}

GENERIC_BUZZWORDS = ["results-driven", "team player", "hardworking", "synergy", "go-getter",
                     "detail-oriented", "dynamic", "self-starter"]


# --------------------------------------------------------------------------- builders
def _contact(p):
    return " | ".join([p["location"], p["email"], p["phone"], *p["links"]])


def _items(entries, mode, tags=None):
    """Convert experience/project entries into renderable items."""
    out = []
    for e in entries:
        bullets = e["bullets"]
        if tags:
            bullets = sorted(bullets, key=lambda b: -len(set(b["tags"]) & set(tags)))
        text = [b["w"] if mode == "weak" else b["s"] for b in bullets]
        if "org" in e:
            out.append({"title": e["title"], "subtitle": e["org"], "dates": e["dates"], "bullets": text})
        else:
            out.append({"title": e["name"], "subtitle": " | ".join(e["tech"]), "dates": "", "bullets": text})
    return out


def _relevance(entry, tags):
    return len(set(entry.get("tags", [])) & set(tags))


def _education(p, baseline=False):
    items = []
    for e in p["education"]:
        detail = e.get("baseline_detail", "") if baseline else e.get("detail", "")
        sub = e["degree"] + (f" | {detail}" if detail else "")
        school = e["school"]
        if not baseline and school == "Senior Secondary School":
            school = "Senior Secondary (Class XII)"
            sub = ""
        items.append({"title": school, "subtitle": sub, "dates": e["dates"], "bullets": []})
    return items


def _skills(p, tags=None):
    cats = list(p["skills"].items())
    if tags:
        role_words = {
            "backend": ["backend", "database", "frameworks", "languages", "concepts"],
            "ml": ["machine", "frameworks", "languages", "libraries"],
            "cv": ["frameworks", "machine", "languages"],
            "security": ["cyber", "languages", "devops"],
            "frontend": ["frontend", "design", "languages"],
            "fullstack": ["frontend", "backend", "database", "devops"],
            "devops": ["devops", "cloud"],
            "android": ["languages", "tools", "databases"],
            "java": ["languages", "concepts"],
            "design": ["design"],
        }
        keys = [w for t in tags for w in role_words.get(t, [])]
        cats.sort(key=lambda kv: min([i for i, w in enumerate(keys) if w in kv[0].lower()] or [99]))
    return [{"category": k, "skills": v} for k, v in cats]


def build(p, variant, target_key=None):
    doc = {"name": p["name"], "contact": _contact(p), "headline": p["headline"], "sections": []}
    S = doc["sections"]
    mode = "weak" if variant == "weak_verbs" else "strong"

    if variant in ("baseline", "weak_verbs"):
        if p["summary_baseline"]:
            S.append({"heading": "Summary", "text": p["summary_baseline"]})
        if p["experience"]:
            S.append({"heading": "Experience", "items": _items(p["experience"], mode)})
        S.append({"heading": "Education", "items": _education(p, baseline=True)})
        S.append({"heading": "Projects", "items": _items(p["projects"], mode)})
        S.append({"heading": "Technical Skills", "skills": _skills(p)})
        _extras(p, S, mode)
        return doc

    if variant == "sparse":
        S.append({"heading": "Summary", "text": p["summary_general"]})
        S.append({"heading": "Education", "items": _education(p)})
        return doc

    tags = None
    if variant == "tailored":
        t = p["targets"][target_key]
        tags = t["tags"]
        doc["headline"] = f"{t['title']} | {p['headline']}"
        S.append({"heading": "Summary", "text": t["summary"]})
    else:
        S.append({"heading": "Summary", "text": p["summary_general"]})

    if variant != "no_skills":
        S.append({"heading": "Technical Skills", "skills": _skills(p, tags)})

    exp, proj = p["experience"], p["projects"]
    if tags:
        exp = sorted(exp, key=lambda e: -_relevance(e, tags))
        proj = sorted(proj, key=lambda e: -_relevance(e, tags))
        relevant = [e for e in proj if _relevance(e, tags) > 0]
        if len(relevant) >= 2:
            proj = relevant
    if exp:
        S.append({"heading": "Experience", "items": _items(exp, mode, tags)})
    S.append({"heading": "Projects", "items": _items(proj, mode, tags)})
    S.append({"heading": "Education", "items": _education(p)})
    _extras(p, S, mode, tags)

    if variant == "keyword_stuffed":
        own = [s for cat in p["skills"].values() for s in cat][:10]
        S.append({"heading": "Keywords", "text": ", ".join((own + GENERIC_BUZZWORDS) * 4)})

    if variant == "unstructured":
        blob = []
        for s in S:
            if "text" in s:
                blob.append(s["text"])
            for it in s.get("items", []):
                blob.append(" ".join([it["title"], it["subtitle"], it["dates"], *it["bullets"]]))
            for c in s.get("skills", []):
                blob.append(" ".join(c["skills"]))
        doc = {"name": p["name"], "contact": "", "headline": "", "sections": [{"heading": None, "text": " ".join(blob)}]}
    return doc


def _extras(p, S, mode, tags=None):
    acts = p["activities"]
    if tags:
        acts = sorted(acts, key=lambda a: -len(set(a["tags"]) & set(tags)))
    if acts:
        S.append({"heading": "Leadership & Activities", "items": [
            {"title": a["title"], "subtitle": "", "dates": a["dates"], "bullets": [a["w"] if mode == "weak" else a["s"]]}
            for a in acts]})
    if p["achievements"]:
        S.append({"heading": "Achievements", "bullets": [a["w"] if mode == "weak" else a["s"] for a in p["achievements"]]})


# --------------------------------------------------------------------------- renderers
def to_text(doc) -> str:
    lines = [doc["name"]]
    if doc["headline"]:
        lines.append(doc["headline"])
    if doc["contact"]:
        lines.append(doc["contact"])
    for s in doc["sections"]:
        lines.append("")
        if s.get("heading"):
            lines.append(s["heading"].upper())
        if "text" in s:
            lines.append(s["text"])
        for it in s.get("items", []):
            head = it["title"] + (f" | {it['dates']}" if it["dates"] else "")
            lines.append(head)
            if it["subtitle"]:
                lines.append(it["subtitle"])
            lines += [f"- {b}" for b in it["bullets"]]
        for c in s.get("skills", []):
            lines.append(f"{c['category']}: {', '.join(c['skills'])}")
        lines += [f"- {b}" for b in s.get("bullets", [])]
    return "\n".join(lines).strip() + "\n"


def to_pdf(doc, path: Path):
    ss = getSampleStyleSheet()
    name = ParagraphStyle("n", parent=ss["Title"], fontSize=18, spaceAfter=2, alignment=TA_CENTER)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=9, alignment=TA_CENTER, textColor="#444444")
    h = ParagraphStyle("h", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=3, textColor="#1f3a5f")
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=12.5)
    bold = ParagraphStyle("bb", parent=body, fontName="Helvetica-Bold")
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731

    flow = [Paragraph(esc(doc["name"]), name)]
    if doc["headline"]:
        flow.append(Paragraph(esc(doc["headline"]), small))
    if doc["contact"]:
        flow.append(Paragraph(esc(doc["contact"]), small))
    for s in doc["sections"]:
        if s.get("heading"):
            flow.append(Paragraph(esc(s["heading"].upper()), h))
        else:
            flow.append(Spacer(1, 6))
        if "text" in s:
            flow.append(Paragraph(esc(s["text"]), body))
        for it in s.get("items", []):
            head = f"<b>{esc(it['title'])}</b>" + (f"   <font color='#555555'>{esc(it['dates'])}</font>" if it["dates"] else "")
            flow.append(Paragraph(head, body))
            if it["subtitle"]:
                flow.append(Paragraph(f"<i>{esc(it['subtitle'])}</i>", body))
            if it["bullets"]:
                flow.append(ListFlowable([ListItem(Paragraph(esc(b), body), leftIndent=10) for b in it["bullets"]],
                                         bulletType="bullet", start="•", leftIndent=12))
            flow.append(Spacer(1, 3))
        for c in s.get("skills", []):
            flow.append(Paragraph(f"<b>{esc(c['category'])}:</b> {esc(', '.join(c['skills']))}", body))
        if s.get("bullets"):
            flow.append(ListFlowable([ListItem(Paragraph(esc(b), body), leftIndent=10) for b in s["bullets"]],
                                     bulletType="bullet", start="•", leftIndent=12))
    _ = bold
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                      topMargin=14 * mm, bottomMargin=14 * mm, title=doc["name"]).build(flow)


def to_docx(doc, path: Path):
    d = Document()
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)
    d.add_heading(doc["name"], level=0)
    if doc["headline"]:
        d.add_paragraph(doc["headline"])
    if doc["contact"]:
        d.add_paragraph(doc["contact"])
    for s in doc["sections"]:
        if s.get("heading"):
            d.add_heading(s["heading"], level=1)
        if "text" in s:
            d.add_paragraph(s["text"])
        for it in s.get("items", []):
            para = d.add_paragraph()
            para.add_run(it["title"]).bold = True
            if it["dates"]:
                para.add_run(f"    {it['dates']}")
            if it["subtitle"]:
                d.add_paragraph(it["subtitle"]).runs[0].italic = True
            for b in it["bullets"]:
                d.add_paragraph(b, style="List Bullet")
        for c in s.get("skills", []):
            para = d.add_paragraph()
            para.add_run(f"{c['category']}: ").bold = True
            para.add_run(", ".join(c["skills"]))
        for b in s.get("bullets", []):
            d.add_paragraph(b, style="List Bullet")
    d.save(str(path))


# --------------------------------------------------------------------------- main
def main():
    RES.mkdir(parents=True, exist_ok=True)
    rows = []
    for pid, p in PROFILES.items():
        plan = [("baseline", None), ("improved", None)]
        plan += [("tailored", k) for k in p["targets"]]
        plan += [(v, None) for v in ("weak_verbs", "no_skills", "keyword_stuffed", "unstructured", "sparse")]
        for variant, target in plan:
            vid = f"{pid}_{variant}" + (f"_{target}" if target else "")
            doc = build(p, variant, target)
            text = to_text(doc)
            (RES / f"{vid}.txt").write_text(text, encoding="utf-8")
            to_pdf(doc, RES / f"{vid}.pdf")
            to_docx(doc, RES / f"{vid}.docx")
            rows.append({
                "id": vid, "profile": pid, "variant": variant, "target_role": target or "",
                "target_title": p["targets"][target]["title"] if target else "",
                "expected_tier": TIER[variant], "degraded": TIER[variant] <= 1,
                "n_chars": len(text), "synthetic": True,
            })
    with open(OUT / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (OUT / "README.md").write_text(README.format(n=len(rows)), encoding="utf-8")
    print(f"wrote {len(rows)} variants x 3 formats to {RES}")
    print(json.dumps({r['id']: r['expected_tier'] for r in rows}, indent=0)[:400])


README = """# Synthetic resume variants (SYNTHETIC — clearly labelled demo/evaluation data)

{n} resume variants generated by `ml/scripts/generate_resume_variants.py` from three
source profiles (`ml/scripts/resume_profiles.py`). The profiles were transcribed from four
real resumes supplied by the project owner (three people; one person supplied two versions).

* Names, e-mails, phone numbers and profile links are **pseudonymized** placeholders.
* Every statement comes from the source resumes. No metric, tool or responsibility was added.
  The one exception is `*_keyword_stuffed`, which appends a repeated keyword block **on purpose**
  as a negative example.
* The originals are stored in `ml/datasets/private/` (git-ignored) and are never committed.

| variant | purpose | expected tier |
|---|---|---|
| tailored_<role> | best version for one target role | 3 |
| improved / baseline | general versions | 2 |
| weak_verbs, no_skills, keyword_stuffed | degraded | 1 |
| unstructured, sparse | badly degraded | 0 |

Use: demo uploads, parser tests (`tests/`), and the ATS robustness check in
`ml/notebooks/05_ats_scoring_engine.ipynb`. **Not used to train any model.**
"""

if __name__ == "__main__":
    main()
