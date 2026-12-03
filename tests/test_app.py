"""Lead-owned UI integration checks using Streamlit's headless test runner."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app.py"


def test_demo_runs_and_invalidates_when_selection_changes():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    app.button[0].click().run()
    assert not app.exception
    assert len(app.session_state["result"].summaries) == 3
    app.multiselect[0].set_value(["DEMO-01"]).run()
    assert "result" not in app.session_state
    app.button[0].click().run()
    assert not app.exception
    assert len(app.session_state["result"].summaries) == 1


def test_empty_topic_or_selection_disables_run():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.multiselect[0].set_value([]).run()
    assert app.button[0].disabled
    app.text_input[0].set_value(" ").run()
    assert app.button[0].disabled
    assert not app.exception



def live_app(monkeypatch, *, configured=False):
    from research_agent import config, discovery
    from research_agent.models import Paper
    paper = Paper("2501.01234", "Authored UI boundary fixture", ("Test Author",), 2025,
                  "https://arxiv.org/abs/2501.01234", "Test abstract")
    monkeypatch.setattr(config, "provider_settings", lambda root: (
        {"GROQ_API_KEY": "ui-test-secret-only", "GROQ_MODEL": "mock-model"} if configured else {}))
    monkeypatch.setattr(discovery, "search_papers", lambda *args, **kwargs: [paper])
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.radio[0].set_value("Live research").run()
    app.button(key="search").click().run()
    app.multiselect[0].set_value([paper.id]).run()
    assert not app.exception
    return app, paper


def test_live_search_does_not_require_a_key_but_analysis_does(monkeypatch):
    app, paper = live_app(monkeypatch)
    assert app.session_state["search_results"][0] == paper
    assert app.button(key="run").disabled
    assert "result" not in app.session_state


def test_live_results_require_review_and_clear_pdf_when_selection_changes(monkeypatch):
    from research_agent import pipeline
    from research_agent.models import Summary, Claim, Passage
    app, paper = live_app(monkeypatch, configured=True)
    summary = Summary(paper, "full_text", (Claim("method", "Test method", (Passage(paper.id, 1, "Test method"),)),))
    result = pipeline.RunResult([summary], [], [], "# Checked fixture", mode="live", selected_count=1)
    monkeypatch.setattr(pipeline, "run_live", lambda *args, **kwargs: result)
    app.button(key="run").click().run()
    assert not app.exception
    assert app.checkbox[0].value is False
    assert len(app.text_area) == 1
    assert not app.get("data_editor")
    pdf_button = next(button for button in app.button if button.label.startswith("Prepare PDF"))
    assert pdf_button.disabled
    app.checkbox[0].check().run()
    pdf_button = next(button for button in app.button if button.label.startswith("Prepare PDF"))
    assert not pdf_button.disabled
    app.session_state["pdf_bytes"] = b"old PDF"
    app.multiselect[0].set_value([]).run()
    assert "result" not in app.session_state and "pdf_bytes" not in app.session_state


def test_live_failure_is_shown_without_a_fake_review(monkeypatch):
    from research_agent import pipeline
    app, paper = live_app(monkeypatch, configured=True)
    def fail(*args, **kwargs):
        raise pipeline.PipelineError([pipeline.PaperFailure(paper, "PDF retrieval", "offline")])
    monkeypatch.setattr(pipeline, "run_live", fail)
    app.button(key="run").click().run()
    assert not app.exception
    assert any("offline" in error.value for error in app.error)
    assert "result" not in app.session_state
    app.multiselect[0].set_value([]).run()
    assert "run_error" not in app.session_state


def test_mode_change_clears_previous_demo_output():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.button(key="run").click().run()
    assert "result" in app.session_state
    app.radio[0].set_value("Live research").run()
    assert "result" not in app.session_state
    assert not app.exception
