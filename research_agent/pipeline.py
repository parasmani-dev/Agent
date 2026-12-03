"""Lead-owned orchestration, partial-failure disclosure and human corrections."""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable, Mapping

from research_agent.discovery import search_papers
from research_agent.extraction import ExtractionError, ExtractionReport, summarize_document, summarize_paper
from research_agent.llm import GroqClient, LLMClient, LLMError
from research_agent.models import Claim, Document, Paper, Summary
from research_agent.reader import MAX_FILE_SIZE, PdfIngestError, download_open_pdf, read_demo, read_pdf_with_report
from research_agent.synthesis import compare_papers, comparison_notes, write_review


@dataclass(frozen=True)
class PaperFailure:
    paper: Paper
    stage: str
    message: str


@dataclass(frozen=True)
class RunResult:
    summaries: list[Summary]
    comparison: list[dict[str, str]]
    notes: list[str]
    review: str
    reports: dict[str, ExtractionReport] = field(default_factory=dict)
    documents: dict[str, Document] = field(default_factory=dict)
    reader_warnings: dict[str, list[str]] = field(default_factory=dict)
    failures: list[PaperFailure] = field(default_factory=list)
    mode: str = "demo"
    selected_count: int = 0
    edited_papers: tuple[str, ...] = ()
    sources: dict[str, dict[str, str]] = field(default_factory=dict)


class PipelineError(RuntimeError):
    def __init__(self, failures: list[PaperFailure]):
        self.failures = failures
        super().__init__("None of the selected papers could be analyzed. Check the errors below and retry.")


def _validate_selection(topic: str, papers: list[Paper], *, demo: bool):
    if not topic.strip():
        raise ValueError("Enter a research topic.")
    if not 1 <= len(papers) <= 5:
        raise ValueError("Select between 1 and 5 papers; 3-5 are recommended for a review.")
    if len({p.id for p in papers}) != len(papers):
        raise ValueError("Select each paper only once.")
    if any(p.is_demo != demo for p in papers):
        raise ValueError("Synthetic demo and real papers must be analyzed separately.")


def _build(topic: str, summaries: list[Summary], **details) -> RunResult:
    review = write_review(topic, summaries)
    failures = details.get("failures", [])
    if failures:
        disclosure = "\n\n## Selected papers excluded from this review\n\n" + "\n".join(
            f"- {failure.paper.title} ({failure.paper.id}): {failure.stage} failed. {failure.message}"
            for failure in failures
        )
        review += disclosure
    return RunResult(summaries, compare_papers(summaries), comparison_notes(summaries), review, **details)


def run_demo(topic: str, papers: list[Paper] | None = None) -> RunResult:
    selected = search_papers(topic) if papers is None else papers
    _validate_selection(topic, selected, demo=True)
    documents = {p.id: read_demo(p) for p in selected}
    summaries = [summarize_paper(documents[p.id]) for p in selected]
    return _build(topic, summaries, documents=documents, selected_count=len(selected))


def run_live(topic: str, papers: list[Paper], *, uploads: Mapping[str, bytes] | None = None,
             client: LLMClient | None = None, max_chunks: int = 8,
             progress: Callable[[int, int, str], None] | None = None) -> RunResult:
    """Read selected real PDFs, extract with reports, and synthesize successful papers.

    An uploaded PDF replaces downloading for that paper only. Original filenames
    are never used. Temporary files are removed even when a stage fails. No live
    error substitutes synthetic fixtures. API calls are sequential and bounded.
    """
    _validate_selection(topic, papers, demo=False)
    uploads = uploads or {}
    if set(uploads) - {p.id for p in papers}:
        raise ValueError("An uploaded PDF does not belong to the selected papers.")
    if not isinstance(max_chunks, int) or isinstance(max_chunks, bool) or not 1 <= max_chunks <= 12:
        raise ValueError("Choose a text-section budget between 1 and 12.")
    client = client if client is not None else GroqClient.from_env()
    summaries, failures = [], []
    documents, reports, warnings, sources = {}, {}, {}, {}
    total = len(papers) * 3 + 1
    with TemporaryDirectory(prefix="research-papers-") as directory:
        folder = Path(directory)
        for index, paper in enumerate(papers):
            stage = "PDF retrieval"
            try:
                if progress:
                    progress(index * 3, total, f"Retrieving {paper.title}")
                if paper.id in uploads:
                    if not isinstance(uploads[paper.id], bytes) or len(uploads[paper.id]) > MAX_FILE_SIZE:
                        raise ValueError("Uploaded PDFs must be bytes no larger than 50 MiB.")
                    path = folder / f"upload-{index}.pdf"
                    path.write_bytes(uploads[paper.id])
                else:
                    path = download_open_pdf(paper, folder)
                with path.open("rb") as stream:
                    checksum = hashlib.file_digest(stream, "sha256").hexdigest()
                stage = "PDF reading"
                if progress:
                    progress(index * 3 + 1, total, f"Reading {paper.title}")
                read = read_pdf_with_report(path, paper)
                stage = "Evidence extraction"
                if progress:
                    progress(index * 3 + 2, total, f"Analyzing {paper.title}")
                extracted = summarize_document(read.document, client, max_chars=6000, max_chunks=max_chunks)
                if all(c.value == "Not reported" for c in extracted.summary.claims):
                    raise ExtractionError("No claims passed evidence validation. Try another PDF or a larger text budget.")
                summaries.append(extracted.summary)
                documents[paper.id] = read.document
                sources[paper.id] = {"sha256": checksum, "input": "upload" if paper.id in uploads else "arxiv download"}
                reports[paper.id] = extracted.report
                warnings[paper.id] = [f"Page {w.page}: {w.message}" for w in read.warnings]
            except (PdfIngestError, ExtractionError, LLMError, OSError, ValueError) as error:
                failures.append(PaperFailure(paper, stage, str(error)))
        if not summaries:
            raise PipelineError(failures)
        if progress:
            progress(total - 1, total, "Comparing evidence and preparing the review")
        result = _build(topic, summaries, reports=reports, documents=documents,
                        reader_warnings=warnings, failures=failures, sources=sources, mode="live", selected_count=len(papers))
        if progress:
            progress(total, total, "Analysis complete - review the evidence")
        return result


def apply_corrections(topic: str, result: RunResult, paper_id: str,
                      rows: list[dict[str, str]]) -> RunResult:
    """Apply explicit human edits, retaining checkable physical-page evidence."""
    original = next((s for s in result.summaries if s.paper.id == paper_id), None)
    if original is None or result.mode != "live":
        raise ValueError("Choose an analyzed real paper to correct.")
    expected = {c.field for c in original.claims}
    if len(rows) != len(expected) or {row["Field"] for row in rows} != expected:
        raise ValueError("Keep the original summary fields.")
    document = result.documents[paper_id]
    available = {p.page for p in document.passages}
    claims = []
    for row in rows:
        value = str(row.get("Value") or "").strip() or "Not reported"
        previous = next(c for c in original.claims if c.field == row["Field"])
        pages_text = str(row.get("Evidence pages") or "").strip()
        if value == "Not reported":
            evidence = ()
        else:
            try:
                pages = {int(n.strip()) for n in pages_text.split(",")}
            except ValueError:
                raise ValueError("Evidence pages must be comma-separated physical PDF page numbers.") from None
            if not pages or not pages <= available:
                raise ValueError("Each reported value needs evidence pages present in this PDF.")
            previous_pages = {p.page for p in previous.evidence}
            evidence = (previous.evidence if value == previous.value and pages == previous_pages else
                        tuple(p for p in document.passages if p.page in pages))
        claims.append(Claim(row["Field"], value, evidence))
    edited = Summary(original.paper, original.source_kind, tuple(claims))
    summaries = [edited if s.paper.id == paper_id else s for s in result.summaries]
    updated = _build(topic, summaries, reports=result.reports, documents=result.documents,
                     reader_warnings=result.reader_warnings, failures=result.failures,
                     mode=result.mode, selected_count=result.selected_count, sources=result.sources,
                     edited_papers=tuple(dict.fromkeys((*result.edited_papers, paper_id))))
    return updated
