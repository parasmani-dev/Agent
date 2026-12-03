"""Tanmay owns paper ingestion, PDF extraction and page-aware passages."""
from pathlib import Path

from research_agent.discovery import fixture_records
from research_agent.models import Document, Paper, Passage


def read_demo(paper: Paper) -> Document:
    if not paper.is_demo:
        raise ValueError("Only synthetic papers can use the demo reader.")
    record = next((r for r in fixture_records() if r["paper"]["id"] == paper.id), None)
    if record is None:
        raise ValueError("Unknown demo paper.")
    passages = tuple(Passage(paper.id, p["page"], p["text"]) for p in record["passages"])
    return Document(paper, passages, "synthetic_full_text")


def read_pdf(path: Path, paper: Paper) -> Document:
    """Basic local text-PDF reader; does not download PDFs or perform OCR."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    passages = tuple(Passage(paper.id, number, text.strip())
                     for number, page in enumerate(reader.pages, 1)
                     if (text := page.extract_text()) and text.strip())
    if not passages:
        raise ValueError("No readable text found. Scanned PDFs need OCR or manual review.")
    return Document(paper, passages, "full_text")
