"""Document parsing, preprocessing, skill extraction, resume and JD parsing."""
from __future__ import annotations

import io

import pymupdf
import pytest
from conftest import SYNTH

from app.nlp.document_parser import DocumentError, extract_text
from app.nlp.jd_parser import parse_job_description
from app.nlp.preprocess import clean_text, normalize_for_model, split_sentences
from app.nlp.resume_parser import months_between, parse_resume
from app.nlp.skills import get_skill_extractor


# ------------------------------------------------------------------ document parsing
def test_pdf_and_docx_extract_same_content():
    pdf = extract_text((SYNTH / "C_improved.pdf").read_bytes(), "x.pdf")
    docx = extract_text((SYNTH / "C_improved.docx").read_bytes(), "x.docx")
    assert pdf.file_type == "pdf" and docx.file_type == "docx"
    for needle in ("VisionSense", "Gyanshree School", "Kafka"):
        assert needle in pdf.text and needle in docx.text


@pytest.mark.parametrize("data,name,code", [
    (b"hello", "resume.txt", "unsupported_type"),
    (b"", "resume.pdf", "empty_file"),
    (b"not a pdf at all", "resume.pdf", "corrupt_file"),
    (b"PK\x03\x04garbage", "resume.docx", "corrupt_file"),
    (b"x", "resume.doc", "unsupported_type"),
])
def test_bad_documents_are_rejected_with_codes(data, name, code):
    with pytest.raises(DocumentError) as e:
        extract_text(data, name)
    assert e.value.code == code


def test_scanned_pdf_requires_ocr():
    """An image-only PDF must be reported as needing OCR, not parsed as an empty resume."""
    img = pymupdf.open()
    page = img.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 200), False)
    pix.clear_with(200)
    page.insert_image(page.rect, pixmap=pix)
    buf = io.BytesIO()
    img.save(buf)
    with pytest.raises(DocumentError) as e:
        extract_text(buf.getvalue(), "scan.pdf")
    assert e.value.code == "ocr_required"


# ------------------------------------------------------------------ preprocessing
def test_clean_text_protects_tech_tokens_and_removes_contacts():
    t = clean_text("Email me@x.com, call +91 98765 43210. Skills: C++, C#, .NET, Node.js https://a.b/c")
    assert "me@x.com" not in t and "98765" not in t and "https" not in t
    assert "cplusplus" in t and "csharp" in t and "dotnet" in t and "nodejs" in t


def test_normalize_lemmatizes_and_drops_stopwords():
    out = normalize_for_model("I was building the services and designing databases").split()
    assert "the" not in out and "was" not in out and "service" in out and "database" in out


def test_split_sentences_handles_bullets():
    assert len(split_sentences("• Built X\n• Designed Y\nSummary line")) == 3


# ------------------------------------------------------------------ skills
@pytest.fixture(scope="module")
def ex():
    return get_skill_extractor()


def test_ambiguous_terms_need_context(ex):
    assert "Go" in ex.extract_names("Built microservices in Go and Python")
    assert "Go" not in ex.extract_names("Let's go over the plan and go the extra mile")
    assert "R" in ex.extract_names("Statistical modeling in R and Python")


def test_excel_verb_sense_and_negation(ex):
    assert "Excel" not in ex.extract_names("You will excel at building apps")
    assert "Excel" in ex.extract_names("Advanced Excel and SQL reporting")
    assert "Docker" not in ex.extract_names("No experience with Docker is needed")


def test_longest_span_wins_and_aliases_canonicalize(ex):
    names = ex.extract_names("Skills: C++, ReactJS, node.js, scikit learn, k8s")
    assert {"C++", "React", "Node.js", "scikit-learn", "Kubernetes"} <= names
    assert "C" not in names


def test_deglue_recovers_pdf_merged_words(ex):
    assert ex.deglue("SkillsQuickBooks WarehousingSQL JavaScript") == "Skills QuickBooks Warehousing SQL JavaScript"
    assert {"QuickBooks", "SQL", "Data Warehousing"} <= ex.extract_names("SkillsQuickBooks Data WarehousingSQL Reporting")


def test_evidence_types(ex):
    text = "SKILLS\nPython, Docker, Kubernetes\n\nPROJECTS\n• Built a REST service in Python deployed with Docker on AWS."
    m = {s.name: s for s in ex.extract(text)}
    assert m["Python"].evidence == "applied" and m["Kubernetes"].evidence == "listed"


# ------------------------------------------------------------------ resume parsing
def test_resume_parser_on_synthetic_variant():
    text = extract_text((SYNTH / "C_improved.pdf").read_bytes(), "c.pdf").text
    r = parse_resume(text)
    assert r.name == "Ishaan Bansal" and r.email == "ishaan.bansal@example.com"
    assert {"summary", "skills", "experience", "projects", "education"} <= set(r.sections_found)
    assert r.highest_degree == "bachelors"
    assert any(e.gpa and e.gpa.startswith("9.96") for e in r.education)
    assert any("JPMorgan" in e.organization for e in r.experience)
    assert {"OpenCV", "MediaPipe", "Java"} <= {s["name"] for s in r.skills}
    assert r.total_experience_months > 0


def test_unstructured_resume_degrades_gracefully():
    r = parse_resume((SYNTH / "B_unstructured.txt").read_text(encoding="utf-8"))
    assert r.sections_found == [] and r.warnings
    assert len(r.skills) > 10  # skills are still found without headings


def test_months_between():
    assert months_between("Jan 2020", "Dec 2020") == 11
    assert months_between("2019", "2021") == 35
    assert months_between("2022", "2020") is None


# ------------------------------------------------------------------ JD parsing
def test_jd_required_vs_preferred_and_requirements():
    jd = parse_job_description("""Machine Learning Engineer
Responsibilities:
- Deploy models on AWS using Docker and Kubernetes
Requirements
- 3+ years of experience in Python and machine learning
- Bachelor's degree in Computer Science
Nice to have
- Experience with LLMs and vector databases""")
    assert jd.title == "Machine Learning Engineer"
    assert jd.min_years_experience == 3 and jd.education_level == "bachelors"
    assert {"Python", "Machine Learning", "AWS", "Docker"} <= set(jd.required_names)
    assert {"Large Language Models", "Vector Databases"} <= set(jd.preferred_names)
    assert jd.responsibilities
