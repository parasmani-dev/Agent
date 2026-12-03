"""Offline tests for the reproducible audit runner; never use a real API key."""
import json
from dataclasses import asdict

from scripts import extract_pdf
from research_agent.models import Document, Paper, Passage


def test_env_file_reads_only_provider_settings_without_shell_evaluation(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "environment-model")
    path = tmp_path / "audit.env"
    path.write_text("# local config\nGROQ_MODEL='file-model'\nGROQ_API_KEY=test-only\n"
                    "SHELL_COMMAND=$(must-not-run)\n", encoding="utf-8")
    config = extract_pdf.load_config(path)
    assert config["GROQ_MODEL"] == "file-model"
    assert config["GROQ_API_KEY"] == "test-only"
    assert "SHELL_COMMAND" not in config
    import os
    assert os.environ["GROQ_MODEL"] == "environment-model"


def test_audit_runner_saves_shared_summary_and_report_without_key(tmp_path, monkeypatch, capsys):
    paper = Paper("AUDIT-TEST", "Authored boundary fixture", ("Test Author",), 2026,
                  "https://example.org/fixture", "")
    metadata = tmp_path / "metadata.json"
    metadata.write_text(json.dumps(asdict(paper)), encoding="utf-8")
    output = tmp_path / "out" / "audit.json"
    document = Document(paper, (Passage(paper.id, 1, "The method is a temporal classifier."),), "full_text")
    monkeypatch.setattr(extract_pdf, "read_pdf", lambda path, record: document)
    class Client:
        model = "offline-boundary-fixture"
        def complete(self, messages):
            return json.dumps({"method": {"value": "A temporal classifier.",
                               "evidence": [{"page": 1, "quote": "The method is a temporal classifier."}]}})
    monkeypatch.setattr(extract_pdf.GroqClient, "from_env", lambda env: Client())
    monkeypatch.setenv("GROQ_API_KEY", "test-key-must-not-be-written")
    assert extract_pdf.main([str(tmp_path / "paper.pdf"), str(metadata), "--output", str(output)]) == 0
    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["summary"]["paper"]["id"] == paper.id
    assert record["report"]["semantic_support_verified"] is False
    assert record["report"]["review_flags"]
    assert "test-key-must-not-be-written" not in output.read_text()
    assert "test-key-must-not-be-written" not in capsys.readouterr().out


def test_shared_handoff_fixture_is_accepted_by_synthesis():
    from pathlib import Path
    from research_agent.models import Summary, Claim
    from research_agent.synthesis import compare_papers, write_review
    record = json.loads((Path(__file__).parent / "fixtures/extraction/handoff.json").read_text())
    data = record["summary"]
    metadata = data["paper"]
    paper = Paper(**{**metadata, "authors": tuple(metadata["authors"])})
    claims = tuple(Claim(c["field"], c["value"], tuple(Passage(**p) for p in c["evidence"]))
                   for c in data["claims"])
    summary = Summary(paper, data["source_kind"], claims)
    rows = compare_papers([summary])
    review = write_review("Authored synthetic boundary test - not a real literature review", [summary])
    assert rows[0]["Result"] == "90% accuracy on the held-out split."
    assert rows[0]["Conditions"] == "20% of clips held out for testing."
    assert "[REAL-1, p. 3]" in review
    assert "[REAL-1]" in review
    assert record["report"]["semantic_support_verified"] is False
