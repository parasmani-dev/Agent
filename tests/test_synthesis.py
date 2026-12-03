
import pytest

from research_agent.models import Paper, Passage, Claim, Summary
from research_agent.synthesis import (
    compare_papers,
    comparison_notes,
    write_review,
    verify_citations,
    export_markdown,
)


def make_summary(
    paper_id="P1",
    dataset="Dataset A",
    method="CNN",
    result="Accuracy: 95%",
    conditions="Train/test split: 80/20",
    limitations="Small dataset",
    year=2024,
):
    paper = Paper(
        id=paper_id,
        title=f"Research Paper {paper_id}",
        authors=("Test Author",),
        year=year,
        source_url=f"https://example.org/{paper_id}",
        abstract="Test abstract",
        is_demo=False,
    )

    fields = {
        "problem": "Research problem",
        "method": method,
        "dataset": dataset,
        "result": result,
        "conditions": conditions,
        "limitations": limitations,
    }

    claims = []

    for field, value in fields.items():
        passage = Passage(
            paper_id=paper_id,
            page=1,
            text=f"{field}: {value}",
        )

        claims.append(
            Claim(
                field=field,
                value=value,
                evidence=(passage,),
            )
        )

    return Summary(
        paper=paper,
        source_kind="full_text",
        claims=tuple(claims),
    )


def test_comparison_contains_required_fields():
    summary = make_summary()

    rows = compare_papers([summary])

    assert len(rows) == 1

    expected = [
        "Paper",
        "Title",
        "Problem",
        "Method",
        "Dataset",
        "Sample Size",
        "Data Split",
        "Metric",
        "Result",
        "Conditions",
        "Limitations",
    ]

    for field in expected:
        assert field in rows[0]


def test_missing_information_is_visible():
    summary = make_summary()

    rows = compare_papers([summary])

    assert rows[0]["Sample Size"] == "Not reported"


def test_different_datasets_are_flagged():
    first = make_summary(paper_id="P1", dataset="Dataset A")
    second = make_summary(
        paper_id="P2",
        dataset="Dataset B",
    )

    notes = comparison_notes([first, second])

    assert any("datasets differ" in note for note in notes)
    assert any("do not rank" in note for note in notes)


def test_different_metrics_are_flagged():
    first = make_summary(
        paper_id="P1",
        result="Accuracy: 95%",
    )

    second = make_summary(
        paper_id="P2",
        result="F1-score: 0.90",
    )

    notes = comparison_notes([first, second])

    assert any("evaluation metrics differ" in note for note in notes)


def test_different_conditions_are_flagged():
    first = make_summary(
        paper_id="P1",
        conditions="Train/test split: 80/20",
    )

    second = make_summary(
        paper_id="P2",
        conditions="Train/test split: 70/30",
    )

    notes = comparison_notes([first, second])

    assert any("testing conditions differ" in note for note in notes)


def test_single_paper_has_no_pairwise_notes():
    summary = make_summary()

    assert comparison_notes([summary]) == []


def test_empty_selection_is_rejected():
    with pytest.raises(ValueError):
        write_review("Research topic", [])


def test_empty_topic_is_rejected():
    with pytest.raises(ValueError):
        write_review(" ", [make_summary()])


def test_duplicate_paper_ids_are_rejected():
    first = make_summary(paper_id="P1")
    second = make_summary(paper_id="P1")

    with pytest.raises(ValueError):
        write_review("Research topic", [first, second])


def test_unknown_citation_is_rejected():
    summary = make_summary()

    with pytest.raises(ValueError, match="Unknown citation"):
        verify_citations(["P1", "UNKNOWN"], [summary])


def test_valid_citations_are_returned_once():
    first = make_summary(paper_id="P1")
    second = make_summary(paper_id="P2")

    result = verify_citations(
        ["P1", "P2", "P1"],
        [first, second],
    )

    assert result == ["P1", "P2"]


def test_real_review_contains_citations_and_references():
    first = make_summary(paper_id="P1")
    second = make_summary(
        paper_id="P2",
        dataset="Dataset B",
        method="SVM",
    )

    review = write_review(
        "Research paper comparison",
        [first, second],
    )

    assert "# Literature Review" in review
    assert "[P1]" in review
    assert "[P2]" in review
    assert "## References" in review
    assert "Author" in review


def test_real_review_distinguishes_reported_limitations():
    summary = make_summary(
        limitations="Limited training data",
    )

    review = write_review("Research topic", [summary])

    assert "Author-reported limitation" in review
    assert "Limited training data" in review
    assert "cannot establish a gap" in review


def test_markdown_export(tmp_path):
    summary = make_summary()

    review = write_review("Research topic", [summary])

    output = export_markdown(
        review,
        tmp_path / "review.md",
    )

    assert output.exists()
    assert output.read_text(encoding="utf-8") == review


def test_demo_review_is_preserved():
    from research_agent.pipeline import run_demo

    result = run_demo("road accident detection")

    assert "SYNTHETIC DEMO" in result.review
    assert "do not prove gaps" in result.review
    assert len(result.comparison) == 3


def test_demo_review_has_references():
    from research_agent.pipeline import run_demo

    result = run_demo("road accident detection")

    assert result.review is not None
    assert len(result.review.strip()) > 0

@pytest.mark.parametrize("result", ["Precision: 95%", "precision: 0.95", "Mean: 10"])
def test_metric_numbers_are_not_sample_sizes(result):
    assert compare_papers([make_summary(result=result)])[0]["Sample Size"] == "Not reported"


@pytest.mark.parametrize("conditions,expected", [("n=1,200; split: 80/20", "1,200"),
                                                  ("sample size: 250", "250")])
def test_explicit_sample_sizes(conditions, expected):
    assert compare_papers([make_summary(conditions=conditions)])[0]["Sample Size"] == expected


@pytest.mark.parametrize("paper_id", ["2501.01234", "hep-th/9901001", "PAPER-01"])
def test_citation_formats_and_locators(paper_id):
    from research_agent.synthesis import _validate_review
    summary = make_summary(paper_id=paper_id)
    _validate_review(f"[{paper_id}] [{paper_id}, p. 1]", [summary])


@pytest.mark.parametrize("citation", ["[9999.99999]", "[hep-th/9999999]",
                                      "[9999.99999, p. 1]", "[UNKNOWN](https://example.org)",
                                      "[P1, p. 99]", "[P1, p. zero]"])
def test_unknown_or_invalid_review_citations_are_rejected(citation):
    from research_agent.synthesis import _validate_review
    with pytest.raises(ValueError):
        _validate_review(citation, [make_summary()])


def test_mixed_synthetic_and_real_sources_are_rejected():
    from research_agent.pipeline import run_demo
    summaries = [make_summary(), run_demo("topic").summaries[0]]
    for action in (compare_papers, comparison_notes):
        with pytest.raises(ValueError, match="separately"):
            action(summaries)
    with pytest.raises(ValueError, match="separately"):
        write_review("topic", summaries)


def test_abstract_only_evidence_is_not_given_pdf_locators():
    from dataclasses import replace
    summary = replace(make_summary(), source_kind="abstract_only")
    with pytest.raises(ValueError, match="Abstract-only"):
        write_review("topic", [summary])


def test_missing_claims_stay_visible_in_review():
    from dataclasses import replace
    summary = replace(make_summary(), claims=make_summary().claims[:1])
    review = write_review("topic", [summary])
    assert "**Dataset:** Not reported" in review
    assert "**Conditions:** Not reported" in review


def test_f1_short_metric_is_recognized():
    assert compare_papers([make_summary(result="F1: 0.90")])[0]["Metric"] == "f1"


def test_review_does_not_invent_disagreement_or_wider_gaps():
    review = write_review("topic", [make_summary(), make_summary(paper_id="P2")])
    assert "cannot establish a gap" in review
    assert "do not establish a disagreement" in review
    assert "same dataset" in review
    assert "[P1, p. 1]" in review


def test_pdf_export_is_bounded_and_keeps_evidence(tmp_path):
    pytest.importorskip("reportlab")
    from pypdf import PdfReader
    from research_agent.synthesis import export_pdf
    summaries = [make_summary(paper_id=f"2501.0000{i}") for i in range(1, 6)]
    review = write_review("Research paper comparison", summaries)
    path = export_pdf(review, tmp_path / "review.pdf")
    reader = PdfReader(path)
    assert 1 <= len(reader.pages) <= 2
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "**" not in text
    for summary in summaries:
        assert summary.paper.id in text
        assert summary.paper.source_url in text
    assert "p. 1" in text
    assert "Page 1" in text


def test_pdf_overflow_does_not_replace_existing_output(tmp_path):
    pytest.importorskip("reportlab")
    from research_agent.synthesis import export_pdf
    path = tmp_path / "existing.pdf"
    path.write_bytes(b"existing output")
    with pytest.raises(ValueError, match="No content was truncated"):
        export_pdf("# Long review\n" + "Long evidence paragraph. " * 4000, path)
    assert path.read_bytes() == b"existing output"


def test_pdf_renders_markdown_tables_and_source_markup_as_data(tmp_path):
    pytest.importorskip("reportlab")
    from pypdf import PdfReader
    from research_agent.synthesis import export_pdf
    path = export_pdf("# Test\n| Paper | Result |\n| --- | --- |\n| P1 | A & B <tag> |", tmp_path / "table.pdf")
    text = PdfReader(path).pages[0].extract_text()
    assert "A & B <tag>" in text
    assert "---" not in text


@pytest.mark.parametrize("content,limit", [("", 2), ("review", 0), ("review", True)])
def test_pdf_rejects_invalid_export_requests(tmp_path, content, limit):
    from research_agent.synthesis import export_pdf
    with pytest.raises(ValueError):
        export_pdf(content, tmp_path / "invalid.pdf", max_pages=limit)


def test_metric_names_are_recognized_after_numbers_and_all_are_compared():
    row = compare_papers([make_summary(result="95% accuracy; F1 score of 0.90")])[0]
    assert row["Metric"] == "accuracy / f1"
    notes = comparison_notes([make_summary(result="95% accuracy"),
                              make_summary(paper_id="P2", result="95% accuracy; 0.90 F1")])
    assert "evaluation metrics differ" in notes[0]


def test_missing_evaluation_details_are_not_claimed_to_differ():
    notes = comparison_notes([make_summary(dataset="Not reported", conditions="Not reported"),
                              make_summary(paper_id="P2")])
    assert "compatibility cannot be established" in notes[0]
    assert "datasets differ" not in notes[0]
    assert "testing conditions differ" not in notes[0]


def test_translation_metrics_are_recognized():
    rows = compare_papers([make_summary(result="BLEU 30.88; ROUGE-L 0.4")])
    assert rows[0]["Metric"] == "bleu / rouge-l"


def test_pdf_preserves_arrow_meaning_and_line_hyphens(tmp_path):
    pytest.importorskip("reportlab")
    from pypdf import PdfReader
    from research_agent.synthesis import export_pdf
    path = export_pdf("# Test\nZero\u2011shot En\u2192It evaluation", tmp_path / "unicode.pdf")
    text = PdfReader(path).pages[0].extract_text()
    assert "Zero-shot En -> It evaluation" in text


def test_pdf_rejects_unrenderable_source_characters_without_losing_them(tmp_path):
    pytest.importorskip("reportlab")
    from research_agent.synthesis import export_pdf
    path = tmp_path / "missing.pdf"
    with pytest.raises(ValueError, match="Download Markdown"):
        export_pdf("# Test\nAuthor: \u4e2d", path)
    assert not path.exists()
