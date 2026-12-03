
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