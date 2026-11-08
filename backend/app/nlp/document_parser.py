"""
PDF / DOCX text extraction with explicit failure modes.

Scanned (image-only) PDFs are detected and reported as `ocr_required` instead of
silently returning an almost-empty resume.
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field

import pymupdf
from docx import Document

from app.nlp.preprocess import normalize_unicode

SUPPORTED = {".pdf": "application/pdf",
             ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
MIN_CHARS_PER_PAGE = 60


class DocumentError(Exception):
    """Raised when a document cannot be turned into usable text."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ExtractedDocument:
    text: str
    pages: int
    file_type: str
    warnings: list[str] = field(default_factory=list)


def _ext(filename: str) -> str:
    name = (filename or "").lower()
    return name[name.rfind("."):] if "." in name else ""


def extract_text(data: bytes, filename: str) -> ExtractedDocument:
    ext = _ext(filename)
    if ext == ".doc":
        raise DocumentError("unsupported_type", "Legacy .doc files are not supported. Save the file as .docx or PDF and upload again.")
    if ext not in SUPPORTED:
        raise DocumentError("unsupported_type", f"Unsupported file type '{ext or 'unknown'}'. Upload a PDF or DOCX resume.")
    if not data:
        raise DocumentError("empty_file", "The uploaded file is empty.")
    return _pdf(data) if ext == ".pdf" else _docx(data)


def _pdf(data: bytes) -> ExtractedDocument:
    if not data.startswith(b"%PDF"):
        raise DocumentError("corrupt_file", "This file does not look like a valid PDF.")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # pymupdf raises several internal types
        raise DocumentError("corrupt_file", f"The PDF could not be opened ({exc.__class__.__name__}).") from exc
    if doc.needs_pass:
        raise DocumentError("encrypted_file", "The PDF is password-protected. Remove the password and upload again.")
    texts, image_pages = [], 0
    for page in doc:
        t = page.get_text("text", sort=True)
        texts.append(t)
        if len(t.strip()) < MIN_CHARS_PER_PAGE and page.get_images(full=False):
            image_pages += 1
    pages = len(doc)
    doc.close()
    text = normalize_unicode("\n".join(texts))
    warnings: list[str] = []
    if len(text) < MIN_CHARS_PER_PAGE:
        if image_pages:
            raise DocumentError(
                "ocr_required",
                "This PDF appears to be a scanned image with no selectable text. OCR is required: export your "
                "resume as a text-based PDF or DOCX (or run it through an OCR tool) and upload again.")
        raise DocumentError("empty_document", "No readable text was found in this PDF.")
    if image_pages:
        warnings.append(f"{image_pages} page(s) look like scanned images; text on those pages may be missing (OCR required).")
    return ExtractedDocument(text=text, pages=pages, file_type="pdf", warnings=warnings)


def _docx(data: bytes) -> ExtractedDocument:
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise DocumentError("corrupt_file", "This file does not look like a valid DOCX document.")
    try:
        d = Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError("corrupt_file", f"The DOCX could not be opened ({exc.__class__.__name__}).") from exc
    lines: list[str] = []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        lines.append(f"• {t}" if "list" in style else t)
    for table in d.tables:  # resumes often put skills in tables
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(" | ".join(dict.fromkeys(cells)))
    text = normalize_unicode("\n".join(lines))
    if len(text) < MIN_CHARS_PER_PAGE:
        raise DocumentError("empty_document", "No readable text was found in this DOCX file. If it only contains images, OCR is required.")
    return ExtractedDocument(text=text, pages=max(1, len(text) // 3000), file_type="docx")
