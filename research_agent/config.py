"""Server-side provider configuration. Never display or cache the returned secrets."""
from pathlib import Path
import os
import tomllib

PROVIDER_KEYS = ("LLM_PROVIDER", "GROQ_API_KEY", "GROQ_MODEL", "GROQ_REASONING_EFFORT")


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if key.strip() in PROVIDER_KEYS:
                    values[key.strip()] = value.strip().strip("\"'")
    return values


def provider_settings(root: Path, *, environ=None) -> dict[str, str]:
    """Precedence: process environment, top-level Streamlit secrets, local .env."""
    values = read_env_file(root / ".env")
    secrets = root / ".streamlit" / "secrets.toml"
    if secrets.is_file():
        try:
            data = tomllib.loads(secrets.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise ValueError("Cannot read provider configuration in .streamlit/secrets.toml.") from None
        values.update({k: str(data[k]) for k in PROVIDER_KEYS if k in data and data[k]})
    env = os.environ if environ is None else environ
    values.update({k: env[k] for k in PROVIDER_KEYS if env.get(k)})
    return values
