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
