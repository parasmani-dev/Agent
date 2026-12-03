
"""Harsha Vardhan: Research paper comparison, review and references."""

from itertools import combinations
from pathlib import Path
import re

from research_agent.models import Summary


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
        r"(?:sample\s*size|participants|subjects|images|samples|n)"
        r"\s*[:=]\s*([^,;\n]+)",
    ])

    data_split = _extract_detail(combined, [
        r"(?:data\s*split|train(?:ing)?/test\s*split|split)"
        r"\s*[:=]\s*([^,;\n]+)",
    ])

    metric = _extract_detail(result, [
        r"(accuracy|precision|recall|f1[- ]?score|auc|roc[- ]auc|mAP|RMSE|MAE)"
        r"\s*[:=]?\s*[\d.]+%?",
    ])

    return {
        "Sample Size": sample_size,
        "Data Split": data_split,
        "Metric": metric,
    }


def compare_papers(summaries: list[Summary]) -> list[dict[str, str]]:
    """Generate comparison rows for selected research papers."""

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
        if dataset_differs:
            reasons.append("datasets differ")

        # Testing condition comparison
        if conditions_differ:
            reasons.append("testing conditions differ")

        # Backward-compatible wording required by test_pipeline.py
        if dataset_differs or conditions_differ:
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

    selected_ids = {summary.paper.id for summary in summaries}
    cited_ids = re.findall(r"\[([A-Za-z0-9_-]+)\]", review)

    unknown = sorted(set(cited_ids) - selected_ids)

    if unknown:
        raise ValueError(
            "Review contains unknown citation ID(s): "
            + ", ".join(unknown)
        )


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

    paper_ids = [summary.paper.id for summary in summaries]

    if len(set(paper_ids)) != len(paper_ids):
        raise ValueError("Duplicate paper IDs are not allowed.")

    # Preserve the synthetic demo behaviour.
    if all(summary.paper.is_demo for summary in summaries):
        return _write_demo_review(topic, summaries)

    # Do not silently generate unsupported real-paper reviews.
    if any(not summary.claims for summary in summaries):
        raise NotImplementedError(
            "Real-paper review requires extracted claims and supporting "
            "evidence. Complete the extraction/provider integration first."
        )

    lines = [
        "# Literature Review",
        "",
        f"**Research topic:** {topic.strip()}",
        "",
        "## Scope",
        "",
        f"This review summarizes {len(summaries)} selected research paper(s). "
        "Its findings are limited to the supplied records and evidence.",
        "",
        "## Individual paper findings",
        "",
    ]

    for summary in summaries:
        paper = summary.paper

        lines.extend([
            f"### {paper.title} [{paper.id}]",
            "",
            f"**Authors:** {', '.join(paper.authors) or MISSING}",
            f"**Year:** {paper.year}",
            f"**Source:** {paper.source_url or MISSING}",
            "",
        ])

        for claim in summary.claims:
            lines.append(
                f"- **{claim.field.title()}:** "
                f"{claim.value}{_claim_locator(claim)}"
            )

        lines.append("")

    # Comparative analysis
    lines.extend([
        "## Comparative analysis",
        "",
    ])

    rows = compare_papers(summaries)

    headers = [
        "Paper",
        "Method",
        "Dataset",
        "Sample Size",
        "Data Split",
        "Metric",
        "Result",
    ]

    lines.append("| " + " | ".join(headers) + " |")
    lines.append(
        "| " + " | ".join(["---"] * len(headers)) + " |"
    )

    for row in rows:
        values = [
            row[header].replace("|", "\\|").replace("\n", " ")
            for header in headers
        ]

        lines.append("| " + " | ".join(values) + " |")

    # Comparability warnings
    lines.extend([
        "",
        "### Comparability warnings",
        "",
    ])

    notes = comparison_notes(summaries)

    if notes:
        lines.extend(f"- {note}" for note in notes)
    else:
        lines.append(
            "Only one paper was selected; pairwise comparison is unavailable."
        )

    # Limitations
    lines.extend([
        "",
        "## Limitations and candidate research gaps",
        "",
        "The following statements distinguish reported limitations from "
        "questions inferred from the selected records.",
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

        if limitation and limitation.value != MISSING:
            lines.append(
                f"- **Author-reported limitation — {summary.paper.id}:** "
                f"{limitation.value}{_claim_locator(limitation)}"
            )

    lines.extend([
        "",
        "**Candidate research questions:** The selected papers do not "
        "address every possible method, dataset or evaluation condition. "
        "Further investigation may be warranted, but these selected records "
        "alone cannot establish a gap across the wider literature.",
        "",
        "## References",
        "",
    ])

    for summary in summaries:
        lines.append(_reference_line(summary.paper))

    lines.extend([
        "",
        "## Review limitations",
        "",
        "This review is based only on the supplied summaries and their "
        "supporting passages. Human verification of evidence and references "
        "is required before academic submission.",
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
) -> Path:
    """Export a Markdown review as a readable PDF."""

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
        )
        from reportlab.lib.units import mm

    except ImportError as exc:
        raise RuntimeError(
            "PDF export requires reportlab. Install it using: "
            "pip install reportlab"
        ) from exc

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    document = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    for line in review.splitlines():
        escaped = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

        if line.startswith("# "):
            story.append(
                Paragraph(escaped[2:], styles["Title"])
            )

        elif line.startswith("## "):
            story.append(
                Paragraph(escaped[3:], styles["Heading2"])
            )

        elif line.startswith("### "):
            story.append(
                Paragraph(escaped[4:], styles["Heading3"])
            )

        elif line.startswith("- "):
            story.append(
                Paragraph(
                    "&#8226; " + escaped[2:],
                    styles["BodyText"],
                )
            )

        elif line.strip():
            story.append(
                Paragraph(escaped, styles["BodyText"])
            )

        else:
            story.append(Spacer(1, 5))

    document.build(story)

    return path
