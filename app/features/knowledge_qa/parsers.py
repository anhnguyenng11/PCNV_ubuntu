from __future__ import annotations

from pathlib import Path
from typing import Any

from app.features.knowledge_qa.ocr import pages_from_ocr_response, run_mistral_ocr
from app.features.knowledge_qa.schemas import ExtractedDocument, ExtractedPage


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def _read_text_file(path: Path) -> list[ExtractedPage]:
    return [{"page": None, "text": path.read_text(encoding="utf-8").strip()}]


def _extract_pdf_text(path: Path) -> list[ExtractedPage]:
    try:
        import fitz
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency pymupdf. Run: pip install -r requirements.txt") from exc

    pages: list[ExtractedPage] = []
    with fitz.open(path) as document:
        for index, page in enumerate(document, start=1):
            text = page.get_text("text").strip()
            if text:
                pages.append({"page": index, "text": text})
    return pages


def _extract_docx_text(path: Path) -> list[ExtractedPage]:
    try:
        from docx import Document
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency python-docx. Run: pip install -r requirements.txt") from exc

    document = Document(path)
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))
    return [{"page": None, "text": "\n\n".join(paragraphs).strip()}]


def _total_text_length(pages: list[ExtractedPage]) -> int:
    return sum(len(page.get("text", "")) for page in pages)


def _extract_with_mistral(path: Path) -> ExtractedDocument:
    raw_ocr = run_mistral_ocr(path)
    pages = pages_from_ocr_response(raw_ocr)
    if not pages:
        raise ValueError("Mistral OCR did not return extractable text.")
    return {"pages": pages, "text_source": "mistral_ocr", "raw_ocr": raw_ocr}


def extract_document(path: str | Path) -> ExtractedDocument:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {suffix}")

    if suffix in {".txt", ".md"}:
        pages = _read_text_file(path)
        if not _total_text_length(pages):
            raise ValueError("Uploaded text file is empty.")
        return {"pages": pages, "text_source": "text", "raw_ocr": None}

    if suffix == ".pdf":
        pages = _extract_pdf_text(path)
        if _total_text_length(pages) >= 500:
            return {"pages": pages, "text_source": "pdf_text", "raw_ocr": None}
        return _extract_with_mistral(path)

    pages = _extract_docx_text(path)
    if _total_text_length(pages) >= 100:
        return {"pages": pages, "text_source": "docx_text", "raw_ocr": None}
    return _extract_with_mistral(path)
