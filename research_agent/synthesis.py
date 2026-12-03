
"""Harsha Vardhan: Research paper comparison, review and references."""

from itertools import combinations
from pathlib import Path
from html import escape
from io import BytesIO
import re

from research_agent.models import Claim, Summary


MISSING = "Not reported"


def _value(summary: Summary, field: str) -> str:
    """Read a summary field without inventing missing information."""
    return summary.get(field) or MISSING


def _extract_detail(text: str, patterns: list[str]) -> str:
    """Extract details only when explicitly reported."""
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return MISSING


def _paper_details(summary: Summary) -> dict[str, str]:
    """Extract sample size, data split and evaluation metric."""

    conditions = _value(summary, "conditions")
    result = _value(summary, "result")
    combined = f"{conditions}; {result}"

    sample_size = _extract_detail(combined, [
        r"\b(?:sample\s*size|participants|subjects|images|samples|n)\b"
        r"\s*[:=]\s*(\d[\d,]*)(?![\d.%])\b",
    ])

    data_split = _extract_detail(combined, [
        r"\b(?:data\s*split|train(?:ing)?/test\s*split|split)\b"
        r"\s*[:=]\s*([^,;\n]+)",
    ])

    metric_names = re.findall(
        r"\b(accuracy|precision|recall|f1(?:[- ]?score)?|roc[- ]auc|auc|mAP|RMSE|MAE)\b",
        result, re.IGNORECASE,
    )
    normalized = {re.sub(r"[- ]?score$", "", name.casefold()) for name in metric_names}
    metric = " / ".join(sorted(normalized)) if normalized else MISSING


    return {
        "Sample Size": sample_size,
        "Data Split": data_split,
        "Metric": metric,
    }


def compare_papers(summaries: list[Summary]) -> list[dict[str, str]]:
    """Generate comparison rows for selected research papers."""

    _validate_sources(summaries)
    rows = []

    for summary in summaries:
        paper = summary.paper
        details = _paper_details(summary)

        rows.append({
            "Paper": paper.id,
            "Title": paper.title,
            "Problem": _value(summary, "problem"),
            "Method": _value(summary, "method"),
            "Dataset": _value(summary, "dataset"),
            "Sample Size": details["Sample Size"],
            "Data Split": details["Data Split"],
            "Metric": details["Metric"],
            "Result": _value(summary, "result"),
            "Conditions": _value(summary, "conditions"),
            "Limitations": _value(summary, "limitations"),
        })

    return rows


def comparison_notes(summaries: list[Summary]) -> list[str]:
    """
    Identify differences between datasets, testing conditions and metrics.

    Preserve both wording contracts used by the existing project tests.
    """

    _validate_sources(summaries)
    notes = []

    for first, second in combinations(summaries, 2):
        reasons = []

        dataset_a = _value(first, "dataset")
        dataset_b = _value(second, "dataset")

        conditions_a = _value(first, "conditions")
        conditions_b = _value(second, "conditions")

        dataset_differs = (
            dataset_a == MISSING
            or dataset_b == MISSING
            or dataset_a.casefold() != dataset_b.casefold()
        )

        conditions_differ = (
            conditions_a == MISSING
            or conditions_b == MISSING
            or conditions_a.casefold() != conditions_b.casefold()
        )

        # Dataset comparison
        if dataset_a == MISSING or dataset_b == MISSING:
            reasons.append("dataset compatibility cannot be established")
        elif dataset_differs:
            reasons.append("datasets differ")

        # Testing condition comparison
        if conditions_a == MISSING or conditions_b == MISSING:
            reasons.append("testing condition compatibility cannot be established")
        elif conditions_differ:
            reasons.append("testing conditions differ")

        # Backward-compatible wording required by test_pipeline.py
        if (dataset_differs or conditions_differ) and MISSING not in (
            dataset_a, dataset_b, conditions_a, conditions_b
        ):
            reasons.append(
                "datasets or testing conditions differ"
            )

        # Metric comparison
        metric_a = _paper_details(first)["Metric"]
        metric_b = _paper_details(second)["Metric"]

        if metric_a == MISSING or metric_b == MISSING:
            reasons.append(
                "metric compatibility cannot be established"
            )
        elif metric_a.casefold() != metric_b.casefold():
            reasons.append("evaluation metrics differ")

        if not reasons:
            reasons.append(
                "matching reported fields do not prove "
                "equivalent evaluation protocols"
            )

        notes.append(
            f"{first.paper.id} / {second.paper.id}: "
            f"{'; '.join(reasons)}; "
            "do not rank methods by score alone."
        )

    return notes


def verify_citations(
    cited_ids: list[str],
    summaries: list[Summary],
) -> list[str]:
    """Verify citation IDs against selected papers."""

    selected_ids = {summary.paper.id for summary in summaries}
    unknown = sorted(set(cited_ids) - selected_ids)

    if unknown:
        raise ValueError(
            "Unknown citation ID(s): " + ", ".join(unknown)
        )

    return sorted(set(cited_ids))


def _claim_locator(claim) -> str:
    """Build a citation locator using supporting evidence pages."""

    pages = sorted({
        passage.page for passage in claim.evidence
    })

    if not pages:
        return ""

    page_text = ", ".join(str(page) for page in pages)

    return (
        f" [{claim.evidence[0].paper_id}, p. {page_text}]"
    )


def _reference_line(paper) -> str:
    """Create a reference using supplied publication metadata."""

    authors = ", ".join(paper.authors) or MISSING

    reference = (
        f"- [{paper.id}] {authors} "
        f"({paper.year}). {paper.title}."
    )

    if paper.source_url:
        reference += f" {paper.source_url}"

    return reference


def _write_demo_review(
    topic: str,
    summaries: list[Summary],
) -> str:
    """Preserve the existing offline synthetic demonstration."""

    lines = [
        "# Demonstration literature review",
        "",
        "SYNTHETIC DEMO: These papers, authors and numbers are fictional. "
        "This is a template draft, not a real literature review.",
        "",
        f"Requested topic: {topic.strip()}",
        "The fixed demonstration corpus concerns camera-based road accident "
        "detection, regardless of the requested topic.",
        "",
        "## Paper findings",
        "",
    ]

    for summary in summaries:
        lines.append(
            f"### {summary.paper.title} [{summary.paper.id}]"
        )

        for claim in summary.claims:
            lines.append(
                f"- {claim.field.title()}: {claim.value}"
                f"{_claim_locator(claim)}"
            )

        lines.append("")

    lines.extend([
        "## Comparison",
        "",
        *[
            f"- {note}"
            for note in comparison_notes(summaries)
        ],
        "",
        "## Candidate questions for human review",
        "",
        "The selected records report these limitations. They suggest "
        "questions to investigate; they do not prove gaps across the wider literature.",
        "",
    ])

    for summary in summaries:
        limitation = next(
            (
                claim
                for claim in summary.claims
                if claim.field == "limitations"
            ),
            None,
        )

        if limitation and limitation.evidence:
            lines.append(
                f"- Investigate the stated limitation: "
                f"{limitation.value}{_claim_locator(limitation)}"
            )

    lines.extend([
        "",
        "## References (fictional demonstration records)",
        "",
    ])

    for summary in summaries:
        lines.append(
            f"- [{summary.paper.id}] "
            f"{', '.join(summary.paper.authors)} "
            f"({summary.paper.year}). {summary.paper.title}. "
            "Synthetic fixture; no DOI or publication URL exists."
        )

    lines.extend([
        "",
        "Human review required: inspect supporting passages, check references, "
        "and verify that experimental protocols support any comparison.",
    ])

    return "\n".join(lines)


def _validate_review(
    review: str,
    summaries: list[Summary],
) -> None:
    """Reject citation IDs not present in the selected papers."""

    cited_ids = []
    for token in re.findall(r"\[([^\]\n]+)\]", review):
        match = re.fullmatch(
            r"([A-Za-z0-9][A-Za-z0-9._/-]*)(?:, p\. ([1-9]\d*(?:, [1-9]\d*)*))?",
            token,
        )
        if not match:
            raise ValueError(f"Malformed citation: [{token}]")
        paper_id, page_text = match.groups()
        cited_ids.append(paper_id)
        if page_text:
            summary = next((s for s in summaries if s.paper.id == paper_id), None)
            if summary is not None:
                allowed = {p.page for c in summary.claims for p in c.evidence}
                if not set(map(int, page_text.split(", "))) <= allowed:
                    raise ValueError(f"Citation has an unsupported page: [{token}]")
    verify_citations(cited_ids, summaries)


def _validate_sources(summaries: list[Summary]) -> None:
    """The shared schema cannot express abstract locators; refuse them explicitly."""
    if len({s.paper.id for s in summaries}) != len(summaries):
        raise ValueError("Duplicate paper IDs are not allowed.")
    demo_flags = {s.paper.is_demo for s in summaries}
    if len(demo_flags) > 1:
        raise ValueError("Synthetic demo and real papers must be reviewed separately.")
    for summary in summaries:
        expected = "synthetic_full_text" if summary.paper.is_demo else "full_text"
        if summary.source_kind != expected:
            raise ValueError(
                "Only full-text summaries are supported. Abstract-only evidence has "
                "no PDF page locator; do not represent it as full text."
            )
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", summary.paper.id):
            raise ValueError("Paper IDs must be valid citation identifiers.")


def write_review(
    topic: str,
    summaries: list[Summary],
) -> str:
    """Generate a traceable Markdown literature review."""

    if not topic or not topic.strip():
        raise ValueError("Enter a research topic.")

    if not summaries:
        raise ValueError(
            "Select at least one paper before generating a review."
        )

    _validate_sources(summaries)
    if all(summary.paper.is_demo for summary in summaries):
        review = _write_demo_review(topic, summaries)
        _validate_review(review, summaries)
        return review
    if any(not summary.claims for summary in summaries):
        raise NotImplementedError(
            "Real-paper review requires extracted claims and supporting evidence."
        )

    lines = [
        "# Literature Review", "", f"**Research topic:** {topic.strip()}", "",
        f"This review covers {len(summaries)} selected full-text papers. Findings "
        "are limited to the supplied summaries; evidence and references require human review.",
        "", "## Paper findings", "",
    ]
    labels = {
        "problem": "Problem", "method": "Method", "dataset": "Dataset",
        "result": "Result", "conditions": "Conditions", "limitations": "Author-reported limitation",
    }
    for summary in summaries:
        lines.extend([f"### {summary.paper.title} [{summary.paper.id}]", ""])
        # Always show all six fields, including genuinely missing information.
        for field, label in labels.items():
            claim = next((c for c in summary.claims if c.field == field), None)
            value = _value(summary, field)
            locator = _claim_locator(claim) if claim and value != MISSING else ""
            lines.append(f"- **{label}:** {value}{locator}")
        lines.append("")

    lines.extend(["## Comparative analysis", ""])
    # Summarize agreement only where reported dataset strings actually match.
    datasets = {}
    for summary in summaries:
        dataset = _value(summary, "dataset")
        if dataset != MISSING:
            datasets.setdefault(dataset.casefold(), []).append(summary)
    for group in datasets.values():
        if len(group) > 1:
            citations = " ".join(
                _claim_locator(next(c for c in s.claims if c.field == "dataset")).strip()
                for s in group
            )
            lines.append(f"The supplied summaries report the same dataset, "
                         f"{group[0].get('dataset')}. {citations}")
    notes = comparison_notes(summaries)
    # Group repeated warnings to keep a 3-5 paper review concise. All factual
    # compatibility statements retain locators to the underlying compared fields.
    grouped_notes = {}
    for (first, second), note in zip(combinations(summaries, 2), notes):
        reason = note.split(": ", 1)[1]
        group = grouped_notes.setdefault(reason, {"pairs": [], "summaries": {}})
        group["pairs"].append(f"{first.paper.id} / {second.paper.id}")
        for summary in (first, second):
            group["summaries"][summary.paper.id] = summary
    for reason, group in grouped_notes.items():
        locators = []
        for summary in group["summaries"].values():
            evidence = tuple(dict.fromkeys(
                p for c in summary.claims if c.field in ("dataset", "conditions", "result")
                for p in c.evidence
            ))
            if evidence:
                locators.append(_claim_locator(Claim("comparison", "evidence", evidence)).strip())
            else:
                locators.append(f"[{summary.paper.id}]")
        lines.append(f"- {'; '.join(group['pairs'])}: {reason} {' '.join(locators)}")
    if not notes:
        lines.append("Only one paper was selected; pairwise comparison is unavailable.")
    lines.extend([
        "", "## Limitations and candidate research gaps", "",
        "Author-reported limitations are listed with evidence above. Candidate research "
        "questions should investigate whether those limitations can be addressed under "
        "comparable evaluation conditions. These selected records alone cannot establish "
        "a gap across the wider literature, and differing scores do not establish a disagreement.",
        "", "## References", "",
        *[_reference_line(s.paper) for s in summaries], "",
        "Human review required: verify each claim against its passages and the original "
        "PDF, then check references before academic submission.",
    ])
    review = "\n".join(lines)
    _validate_review(review, summaries)
    return review


def export_markdown(
    review: str,
    output_path: str | Path,
) -> Path:
    """Save the generated review as Markdown."""

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(review, encoding="utf-8")

    return path


def export_pdf(
    review: str,
    output_path: str | Path,
    *,
    max_pages: int = 2,
) -> Path:
    """Render the review at readable size; reject overflow without truncating text.

    Install the optional requirements-export.txt. Output is only replaced after
    page-count validation; a failed export leaves an existing file untouched.
    """
    if not review.strip():
        raise ValueError("Cannot export an empty review.")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or max_pages < 1:
        raise ValueError("max_pages must be a positive integer.")
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
        from reportlab.lib import colors
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "PDF export requires optional dependencies: pip install -r requirements-export.txt"
        ) from exc

    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize = 9
    styles["BodyText"].leading = 11
    styles["BodyText"].spaceAfter = 2
    styles["BodyText"].spaceBefore = 0
    for name, size in [("Title", 17), ("Heading2", 11), ("Heading3", 10)]:
        styles[name].fontSize = size
        styles[name].leading = size + 2
        styles[name].spaceBefore = 5
        styles[name].spaceAfter = 4
    styles["BodyText"].splitLongWords = True

    def inline(text):
        # Only our limited Markdown emphasis becomes markup; source HTML is data.
        text = escape(text).replace("—", "-").replace("–", "-")
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)

    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=17*mm,
                                 leftMargin=17*mm, topMargin=14*mm, bottomMargin=15*mm)
    story = []
    lines = review.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("| "):
            table_lines = []
            while i < len(lines) and lines[i].startswith("| "):
                table_lines.append(lines[i]); i += 1
            cells = []
            for row in table_lines:
                values = re.split(r"(?<!\\)\|", row.strip().strip("|"))
                if all(re.fullmatch(r"\s*:?-+:?\s*", v) for v in values):
                    continue
                cells.append([Paragraph(inline(v.strip().replace(r"\|", "|")), styles["BodyText"])
                              for v in values])
            if cells:
                table = Table(cells, colWidths=[document.width/len(cells[0])]*len(cells[0]),
                              repeatRows=1, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#edf2f7")),
                    ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#cbd5e0")),
                    ("VALIGN", (0,0), (-1,-1), "TOP"),
                ]))
                story.append(table)
            continue
        if line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), styles["Heading2"]))
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), styles["Heading3"]))
        elif line.strip():
            text = "&#8226; " + inline(line[2:]) if line.startswith("- ") else inline(line)
            story.append(Paragraph(text, styles["BodyText"]))
        else:
            pass  # Heading keepWithNext must reach text rather than a blank spacer.
        i += 1

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(A4[0]-17*mm, 8*mm, f"Page {doc.page}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    data = buffer.getvalue()
    pages = len(PdfReader(BytesIO(data)).pages)
    if pages > max_pages:
        raise ValueError(
            f"Review renders to {pages} pages; limit is {max_pages}. "
            "Shorten the supplied summaries or explicitly choose a larger max_pages. "
            "No content was truncated or output file replaced."
        )
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path
