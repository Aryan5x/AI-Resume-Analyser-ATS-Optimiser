"""Structured resume document <-> text, and ATS-friendly PDF / DOCX rendering of resume versions."""
from __future__ import annotations

import io

from docx import Document
from docx.shared import Pt
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer


def doc_from_parsed(parsed: dict) -> dict:
    """Build an editable structured document from parser output."""
    links = parsed.get("links") or {}
    contact = " | ".join(x for x in [parsed.get("location"), parsed.get("email"), parsed.get("phone"), *links.values()] if x)
    sections = []
    if parsed.get("summary"):
        sections.append({"heading": "Summary", "text": parsed["summary"]})
    cats = parsed.get("skills_by_category") or {}
    if cats:
        sections.append({"heading": "Technical Skills", "skills": [{"category": k, "skills": v} for k, v in cats.items() if k != "Soft Skills"]})
    for key, heading in (("experience", "Experience"), ("projects", "Projects")):
        items = [{"title": e.get("title", ""), "subtitle": e.get("organization", ""),
                  "dates": " - ".join(x for x in [e.get("start"), e.get("end")] if x), "bullets": e.get("bullets", [])}
                 for e in parsed.get(key, [])]
        if items:
            sections.append({"heading": heading, "items": items})
    edu = [{"title": e.get("institution") or e.get("degree", ""), "subtitle": e.get("degree", "") if e.get("institution") else "",
            "dates": e.get("end") or "", "bullets": [f"GPA: {e['gpa']}"] if e.get("gpa") else []} for e in parsed.get("education", [])]
    if edu:
        sections.append({"heading": "Education", "items": edu})
    for key, heading in (("certifications", "Certifications"), ("achievements", "Achievements"), ("leadership", "Leadership & Activities")):
        if parsed.get(key):
            sections.append({"heading": heading, "bullets": parsed[key]})
    return {"name": parsed.get("name") or "", "headline": parsed.get("headline") or "", "contact": contact, "sections": sections}


def doc_to_text(doc: dict) -> str:
    lines = [doc.get("name", "")]
    for k in ("headline", "contact"):
        if doc.get(k):
            lines.append(doc[k])
    for s in doc.get("sections", []):
        lines += ["", (s.get("heading") or "").upper()]
        if s.get("text"):
            lines.append(s["text"])
        for it in s.get("items", []):
            lines.append(it.get("title", "") + (f" | {it['dates']}" if it.get("dates") else ""))
            if it.get("subtitle"):
                lines.append(it["subtitle"])
            lines += [f"• {b}" for b in it.get("bullets", [])]
        for c in s.get("skills", []):
            lines.append(f"{c['category']}: {', '.join(c['skills'])}")
        lines += [f"• {b}" for b in s.get("bullets", [])]
    return "\n".join(lines).strip() + "\n"


def _esc(t: str) -> str:
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_pdf(doc: dict) -> bytes:
    ss = getSampleStyleSheet()
    name = ParagraphStyle("n", parent=ss["Title"], fontSize=18, spaceAfter=2, alignment=TA_CENTER)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=9, alignment=TA_CENTER, textColor="#444444")
    h = ParagraphStyle("h", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=3, textColor="#1f3a5f")
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=12.5)
    flow = [Paragraph(_esc(doc.get("name") or "Resume"), name)]
    for k in ("headline", "contact"):
        if doc.get(k):
            flow.append(Paragraph(_esc(doc[k]), small))

    def bullets(items):
        return ListFlowable([ListItem(Paragraph(_esc(b), body), leftIndent=10) for b in items], bulletType="bullet", start="•", leftIndent=12)

    for s in doc.get("sections", []):
        flow.append(Paragraph(_esc((s.get("heading") or "").upper()), h))
        if s.get("text"):
            flow.append(Paragraph(_esc(s["text"]), body))
        for it in s.get("items", []):
            head = f"<b>{_esc(it.get('title', ''))}</b>" + (f"   <font color='#555555'>{_esc(it['dates'])}</font>" if it.get("dates") else "")
            flow.append(Paragraph(head, body))
            if it.get("subtitle"):
                flow.append(Paragraph(f"<i>{_esc(it['subtitle'])}</i>", body))
            if it.get("bullets"):
                flow.append(bullets(it["bullets"]))
            flow.append(Spacer(1, 3))
        for c in s.get("skills", []):
            flow.append(Paragraph(f"<b>{_esc(c['category'])}:</b> {_esc(', '.join(c['skills']))}", body))
        if s.get("bullets"):
            flow.append(bullets(s["bullets"]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                      title=doc.get("name") or "Resume").build(flow)
    return buf.getvalue()


def render_docx(doc: dict) -> bytes:
    d = Document()
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10.5)
    d.add_heading(doc.get("name") or "Resume", level=0)
    for k in ("headline", "contact"):
        if doc.get(k):
            d.add_paragraph(doc[k])
    for s in doc.get("sections", []):
        d.add_heading(s.get("heading") or "", level=1)
        if s.get("text"):
            d.add_paragraph(s["text"])
        for it in s.get("items", []):
            p = d.add_paragraph()
            p.add_run(it.get("title", "")).bold = True
            if it.get("dates"):
                p.add_run(f"    {it['dates']}")
            if it.get("subtitle"):
                d.add_paragraph(it["subtitle"]).runs[0].italic = True
            for b in it.get("bullets", []):
                d.add_paragraph(b, style="List Bullet")
        for c in s.get("skills", []):
            p = d.add_paragraph()
            p.add_run(f"{c['category']}: ").bold = True
            p.add_run(", ".join(c["skills"]))
        for b in s.get("bullets", []):
            d.add_paragraph(b, style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
