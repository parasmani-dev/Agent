"""Harsha Vardhan owns comparison, synthesis, references and exports."""
from itertools import combinations

from research_agent.models import Summary


def compare_papers(summaries: list[Summary]) -> list[dict[str, str]]:
    return [{"Paper": s.paper.id, "Title": s.paper.title,
             **{field.title(): s.get(field) for field in
                ("problem", "method", "dataset", "result", "conditions", "limitations")}}
            for s in summaries]


def comparison_notes(summaries: list[Summary]) -> list[str]:
    notes = []
    for a, b in combinations(summaries, 2):
        conditions = ("dataset", "conditions")
        if any(a.get(k) == "Not reported" or b.get(k) == "Not reported" for k in conditions):
            reason = "comparison conditions are incomplete"
        elif any(a.get(k) != b.get(k) for k in conditions):
            reason = "datasets or testing conditions differ"
        else:
            reason = "matching labels alone do not establish equivalent evaluation protocols"
        notes.append(f"{a.paper.id} / {b.paper.id}: {reason}; do not rank methods by score alone.")
    return notes


def write_review(topic: str, summaries: list[Summary]) -> str:
    """Deterministic, inspectable demo draft; no claim of research novelty."""
    if not summaries:
        raise ValueError("Select at least one paper before generating a review.")
    if not all(s.paper.is_demo for s in summaries):
        raise NotImplementedError("Real-paper literature synthesis is not implemented yet.")
    lines = ["# Demonstration literature review", "",
             "SYNTHETIC DEMO: These papers, authors and numbers are fictional. "
             "This is a template draft, not a real literature review.", "",
             f"Requested topic: {topic.strip()}",
             "The fixed demonstration corpus concerns camera-based road accident detection, "
             "regardless of the requested topic.", "", "## Paper findings", ""]
    for s in summaries:
        lines.append(f"### {s.paper.title} [{s.paper.id}]")
        for c in s.claims:
            pages = ", ".join(str(n) for n in sorted({p.page for p in c.evidence}))
            locator = f" [{s.paper.id}, p. {pages}]" if pages else ""
            lines.append(f"- {c.field.title()}: {c.value}{locator}")
        lines.append("")
    lines += ["## Comparison", "", *["- " + n for n in comparison_notes(summaries)], "",
              "## Candidate questions for human review", "",
              "The selected records report these limitations. They suggest questions to "
              "investigate; they do not prove gaps across the wider literature.", ""]
    for s in summaries:
        limitation = next((c for c in s.claims if c.field == "limitations"), None)
        if limitation and limitation.evidence:
            pages = ", ".join(str(p.page) for p in limitation.evidence)
            lines.append(f"- Investigate the stated limitation: {limitation.value} "
                         f"[{s.paper.id}, p. {pages}]")
    lines += ["", "## References (fictional demonstration records)", ""]
    for s in summaries:
        p = s.paper
        lines.append(f"- [{p.id}] {', '.join(p.authors)} ({p.year}). {p.title}. "
                     "Synthetic fixture; no DOI or publication URL exists.")
    lines += ["", "Human review required: inspect supporting passages, check references, "
              "and verify that experimental protocols support any comparison."]
    return "\n".join(lines)
