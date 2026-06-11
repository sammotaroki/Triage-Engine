"""Extract plain text from CV files (.pdf / .docx).

Image-based PDFs (scans) that yield almost no text return NEEDS_MANUAL_REVIEW
so the pipeline can flag them instead of crashing.
"""

from pathlib import Path

import pdfplumber
from docx import Document

NEEDS_MANUAL_REVIEW = "__NEEDS_MANUAL_REVIEW__"
MIN_PDF_CHARS = 200


def extract_text(filepath: str | Path) -> str:
    """Return the text content of a .pdf or .docx file.

    Returns NEEDS_MANUAL_REVIEW if a PDF yields fewer than MIN_PDF_CHARS
    characters (likely an image-based scan).
    Raises ValueError for unsupported extensions.
    """
    path = Path(filepath)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        text = "\n".join(pages).strip()
        if len(text) < MIN_PDF_CHARS:
            return NEEDS_MANUAL_REVIEW
        return text

    if suffix == ".docx":
        doc = Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        return "\n".join(part for part in parts if part.strip()).strip()

    raise ValueError(f"Unsupported file type: {suffix or '(no extension)'} ({path.name})")
