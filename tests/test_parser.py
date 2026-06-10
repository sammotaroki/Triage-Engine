"""Unit tests for src.parser.extract_text against 3 generated sample files:
a normal text PDF, a DOCX, and a near-empty (image-like) PDF.
"""

import pytest
from docx import Document

from src.generate_cvs import render_pdf
from src.parser import NEEDS_MANUAL_REVIEW, extract_text

CV_TEXT = """Maya Lindqvist
Senior Backend Developer
maya.lindqvist@example.com | +1 (555) 0142 | Austin, TX

PROFESSIONAL SUMMARY
Backend developer with 7 years of experience building Python services for
high-traffic platforms. Comfortable owning systems end to end.

EXPERIENCE
Senior Backend Developer - Norvik Systems (2021-present)
- Designed event-driven microservices handling 40M requests/day
- Cut p99 latency 38% by re-architecting the caching layer

EDUCATION
BSc Computer Science, Fictional State University

SKILLS
- Python, FastAPI, PostgreSQL, Redis, AWS, Kubernetes
"""


@pytest.fixture
def text_pdf(tmp_path):
    path = tmp_path / "candidate_cv.pdf"
    render_pdf(CV_TEXT, path)
    return path


@pytest.fixture
def docx_file(tmp_path):
    path = tmp_path / "candidate_cv.docx"
    doc = Document()
    for line in CV_TEXT.splitlines():
        doc.add_paragraph(line)
    doc.save(str(path))
    return path


@pytest.fixture
def imagelike_pdf(tmp_path):
    """A PDF with almost no extractable text, mimicking a scanned CV."""
    path = tmp_path / "scanned_cv.pdf"
    render_pdf("scan", path)
    return path


def test_pdf_extraction(text_pdf):
    text = extract_text(text_pdf)
    assert text != NEEDS_MANUAL_REVIEW
    assert "Maya Lindqvist" in text
    assert "40M requests/day" in text
    assert len(text) >= 200


def test_docx_extraction(docx_file):
    text = extract_text(docx_file)
    assert "Maya Lindqvist" in text
    assert "PostgreSQL" in text


def test_imagelike_pdf_flagged(imagelike_pdf):
    assert extract_text(imagelike_pdf) == NEEDS_MANUAL_REVIEW


def test_unsupported_extension(tmp_path):
    bad = tmp_path / "cv.txt"
    bad.write_text("hello")
    with pytest.raises(ValueError):
        extract_text(bad)
