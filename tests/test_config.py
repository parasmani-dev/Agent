from pathlib import Path
import pytest

from research_agent.config import provider_settings, read_env_file


def test_server_configuration_precedence(tmp_path):
    (tmp_path / ".env").write_text("GROQ_API_KEY=local-test\nGROQ_MODEL=local-model\nIGNORED=$(never-run)\n")
    (tmp_path / ".streamlit").mkdir()
    (tmp_path / ".streamlit/secrets.toml").write_text('GROQ_API_KEY="secret-test"\nGROQ_MODEL="secret-model"\n')
    settings = provider_settings(tmp_path, environ={"GROQ_MODEL": "process-model"})
    assert settings["GROQ_API_KEY"] == "secret-test"
    assert settings["GROQ_MODEL"] == "process-model"
    assert "IGNORED" not in settings


def test_configuration_is_optional_for_offline_use(tmp_path):
    assert provider_settings(tmp_path, environ={}) == {}


def test_bad_secret_configuration_has_safe_error(tmp_path):
    (tmp_path / ".streamlit").mkdir()
    (tmp_path / ".streamlit/secrets.toml").write_text('GROQ_API_KEY="test-secret-not-closed')
    with pytest.raises(ValueError) as info:
        provider_settings(tmp_path, environ={})
    assert "test-secret" not in str(info.value)
