import urllib.error
import urllib.request

import pytest

from research_agent import discovery
from research_agent.discovery import DiscoveryError, search_papers
from research_agent.extraction import summarize_paper
from research_agent.models import Claim, Document, Paper, Passage, Summary
from research_agent.pipeline import run_demo
from research_agent.synthesis import write_review


def test_full_demo_has_traceable_claims_and_references():
    run = run_demo("road accident detection")
    assert len(run.summaries) == len(run.comparison) == 3
    for summary in run.summaries:
        assert f"[{summary.paper.id}]" in run.review
        for claim in summary.claims:
            assert claim.evidence
            assert all(p.paper_id == summary.paper.id for p in claim.evidence)
            assert any(claim.value in p.text for p in claim.evidence)
    assert "SYNTHETIC DEMO" in run.review
    assert "do not prove gaps" in run.review


def test_different_tests_are_not_ranked_by_score():
    run = run_demo("road accidents")
    assert len(run.notes) == 3
    assert all("datasets or testing conditions differ" in n for n in run.notes)
    assert all("do not rank" in n for n in run.notes)


def test_selection_is_respected():
    papers = search_papers("topic")
    run = run_demo("topic", papers[:1])
    assert len(run.summaries) == 1
    assert run.notes == []
    assert "DEMO-02" not in run.review


def test_missing_fields_are_not_invented():
    paper = search_papers("topic")[0]
    doc = Document(paper, (Passage(paper.id, 1, "problem: Detect accidents."),),
                   "synthetic_full_text")
    summary = summarize_paper(doc)
    assert summary.get("dataset") == "Not reported"
    assert next(c for c in summary.claims if c.field == "dataset").evidence == ()


def test_rejects_cross_paper_or_missing_evidence():
    paper = search_papers("topic")[0]
    with pytest.raises(ValueError):
        Summary(paper, "full_text", (Claim("result", "99%", ()),))
    with pytest.raises(ValueError):
        Summary(paper, "full_text", (Claim("result", "99%", (Passage("other", 1, "99%"),)),))
    with pytest.raises(ValueError):
        Document(paper, (Passage("other", 1, "text"),), "full_text")


def test_rejects_empty_selection_and_topic():
    with pytest.raises(ValueError):
        search_papers(" ")
    with pytest.raises(ValueError):
        run_demo("topic", [])


def test_live_features_do_not_silently_return_fake_papers(monkeypatch):
    for name in ("GROQ_API_KEY", "GROQ_MODEL", "LLM_PROVIDER", "GROQ_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(discovery, "_last_request_time", None)

    def fail_network(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", fail_network)
    with pytest.raises(DiscoveryError):
        search_papers("topic", demo=False)

    paper = Paper("real", "Actual paper", ("Author",), 2025, "", "abstract")
    doc = Document(paper, (Passage("real", 1, "Text"),), "full_text")
    with pytest.raises(NotImplementedError):
        summarize_paper(doc)
    with pytest.raises(NotImplementedError):
        write_review("topic", [Summary(paper, "full_text", ())])


def test_live_discovery_returns_non_demo_papers(monkeypatch):
    monkeypatch.setattr(discovery, "_last_request_time", None)
    payload = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<feed xmlns="http://www.w3.org/2005/Atom">'
        b"<entry>"
        b"<id>http://arxiv.org/abs/2501.01234v1</id>"
        b"<title>Live Road Safety Study</title>"
        b"<author><name>Ada Lovelace</name></author>"
        b"<published>2025-01-10T00:00:00Z</published>"
        b"<summary>Evaluates accident detection on traffic cameras.</summary>"
        b"</entry>"
        b"</feed>"
    )

    class _FakeResponse:
        def read(self) -> bytes:
            return payload

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _FakeResponse())

    papers = search_papers("road accidents", limit=1, demo=False)

    assert papers == [
        Paper(
            id="2501.01234",
            title="Live Road Safety Study",
            authors=("Ada Lovelace",),
            year=2025,
            source_url="https://arxiv.org/abs/2501.01234",
            abstract="Evaluates accident detection on traffic cameras.",
            is_demo=False,
        )
    ]
