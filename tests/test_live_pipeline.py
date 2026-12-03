"""Four-module boundary checks. All papers/text below are authored test fixtures."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from research_agent import pipeline
from research_agent.extraction import FIELDS
from research_agent.models import Paper
from research_agent.reader import DownloadFailed


PAPER = Paper("2501.01234", "Authored integration fixture", ("Test Author",), 2025,
              "https://arxiv.org/abs/2501.01234", "")


def pdf_bytes():
    out = BytesIO()
    canvas = Canvas(out)
    for text in ("A temporal classifier detects events.",
                 "Dataset: NightSet contains 400 clips. Evaluation uses a 20% held-out split.",
                 "Result: 90% accuracy. No rain evaluation was performed."):
        canvas.drawString(50, 750, text)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


class Client:
    model = "offline-integration-fixture"
    def __init__(self):
        self.calls = 0
    def complete(self, messages):
        self.calls += 1
        values = {
            "problem": ("Detect events.", 1, "classifier detects events"),
            "method": ("A temporal classifier.", 1, "A temporal classifier detects events"),
            "dataset": ("NightSet, 400 clips.", 2, "NightSet contains 400 clips"),
            "result": ("90% accuracy.", 3, "Result: 90% accuracy"),
            "conditions": ("20% held-out split.", 2, "Evaluation uses a 20% held-out split"),
            "limitations": ("No rain evaluation.", 3, "No rain evaluation was performed"),
        }
        return json.dumps({field: {"value": value, "evidence": [{"page": page, "quote": quote}]}
                           for field, (value, page, quote) in values.items()})


def run_fixture(monkeypatch=None, papers=None):
    return pipeline.run_live("Test topic", papers or [PAPER],
                             uploads={p.id: pdf_bytes() for p in (papers or [PAPER])}, client=Client())


def edit_rows(summary):
    return [{"Field": c.field, "Value": c.value,
             "Evidence pages": ",".join(str(p.page) for p in c.evidence)} for c in summary.claims]


def test_download_read_extract_synthesize_and_cleanup(monkeypatch):
    paths = []
    def download(paper, folder):
        path = folder / "download.pdf"
        path.write_bytes(pdf_bytes())
        paths.append(path)
        return path
    monkeypatch.setattr(pipeline, "download_open_pdf", download)
    progress = []
    result = pipeline.run_live("Test topic", [PAPER], client=Client(),
                               progress=lambda *event: progress.append(event))
    assert result.mode == "live" and result.selected_count == 1
    assert result.summaries[0].get("result") == "90% accuracy."
    assert result.reports[PAPER.id].semantic_support_verified is False
    assert result.reports[PAPER.id].review_flags
    assert {p.page for p in result.documents[PAPER.id].passages} == {1, 2, 3}
    assert f"[{PAPER.id}, p. 3]" in result.review
    assert result.comparison[0]["Metric"] == "accuracy"
    assert progress[-1][0] == progress[-1][1]
    assert paths and all(not path.exists() for path in paths)


def test_upload_does_not_make_a_download_request(monkeypatch):
    def unexpected(*args):
        pytest.fail("Uploaded papers must not be downloaded")
    monkeypatch.setattr(pipeline, "download_open_pdf", unexpected)
    assert run_fixture().summaries[0].paper.id == PAPER.id


def test_partial_failure_is_disclosed_and_never_replaced_with_demo(monkeypatch):
    unavailable = replace(PAPER, id="2501.99999", title="Unavailable test fixture")
    def download(paper, folder):
        raise DownloadFailed("Source unavailable")
    monkeypatch.setattr(pipeline, "download_open_pdf", download)
    result = pipeline.run_live("Test topic", [unavailable, PAPER],
                               uploads={PAPER.id: pdf_bytes()}, client=Client())
    assert result.selected_count == 2 and len(result.summaries) == 1
    assert result.failures[0].paper == unavailable
    assert "Unavailable test fixture" in result.review and "Source unavailable" in result.review
    assert all(not s.paper.is_demo for s in result.summaries)


def test_all_failed_has_actionable_errors_and_no_review(monkeypatch):
    monkeypatch.setattr(pipeline, "download_open_pdf", lambda *args: (_ for _ in ()).throw(DownloadFailed("offline")))
    client = Client()
    with pytest.raises(pipeline.PipelineError) as info:
        pipeline.run_live("topic", [PAPER], client=client)
    assert info.value.failures[0].message == "offline"
    assert client.calls == 0


@pytest.mark.parametrize("papers", [[], [PAPER, PAPER], [replace(PAPER, is_demo=True)],
                                    [replace(PAPER, id=str(n)) for n in range(6)]])
def test_invalid_selections_fail_before_any_model_call(papers):
    client = Client()
    with pytest.raises(ValueError):
        pipeline.run_live("topic", papers, client=client)
    assert client.calls == 0


def test_unsupported_upload_does_not_silently_succeed():
    with pytest.raises(pipeline.PipelineError) as info:
        pipeline.run_live("topic", [PAPER], uploads={PAPER.id: b"not a PDF"}, client=Client())
    assert info.value.failures[0].stage == "PDF reading"


def test_all_unknown_fields_do_not_generate_a_successful_review():
    class Empty(Client):
        def complete(self, messages):
            return json.dumps({f: {"value": "Not reported", "evidence": []} for f in FIELDS})
    with pytest.raises(pipeline.PipelineError, match="None of the selected"):
        pipeline.run_live("topic", [PAPER], uploads={PAPER.id: pdf_bytes()}, client=Empty())


def test_human_corrections_retain_original_report_and_new_page_evidence():
    result = run_fixture()
    rows = edit_rows(result.summaries[0])
    row = next(r for r in rows if r["Field"] == "result")
    row.update({"Value": "90% accuracy on the held-out split.", "Evidence pages": "2,3"})
    corrected = pipeline.apply_corrections("Test topic", result, PAPER.id, rows)
    assert corrected.edited_papers == (PAPER.id,)
    assert corrected.reports == result.reports
    assert corrected.reports[PAPER.id].semantic_support_verified is False
    assert "p. 2, 3" in corrected.review
    assert result.summaries[0].get("result") == "90% accuracy."


def test_invalid_correction_leaves_previous_result_intact():
    result = run_fixture()
    rows = edit_rows(result.summaries[0])
    rows[0]["Evidence pages"] = "99"
    with pytest.raises(ValueError, match="present in this PDF"):
        pipeline.apply_corrections("Test topic", result, PAPER.id, rows)
    assert result.edited_papers == ()


def test_literal_brackets_in_source_prose_are_not_unknown_citations():
    paper = replace(PAPER, title="Authored study [revised]")
    result = run_fixture(papers=[paper])
    assert r"study \[revised\]" in result.review


def test_audit_hash_identifies_the_uploaded_pdf_bytes():
    import hashlib
    pdf = pdf_bytes()
    result = pipeline.run_live("topic", [PAPER], uploads={PAPER.id: pdf}, client=Client())
    assert result.sources[PAPER.id] == {"sha256": hashlib.sha256(pdf).hexdigest(), "input": "upload"}
    rows = edit_rows(result.summaries[0])
    corrected = pipeline.apply_corrections("topic", result, PAPER.id, rows)
    assert corrected.sources == result.sources
