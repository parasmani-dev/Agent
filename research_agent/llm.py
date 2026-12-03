"""LLM provider adapter for live extraction (Nishanth).

Groq is reached through its OpenAI-compatible chat endpoint using only the
standard library, so this module adds no dependency. Keys and the model name
come from the process environment, never from source code, and the key is never
included in an error message. Every failure raises an explicit exception; this
module never returns fake or fixture text.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Mapping, Protocol

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
DEFAULT_TIMEOUT_SECONDS = 60


class LLMError(Exception):
    """Base class for problems reaching or configuring the model provider."""


class ProviderNotConfiguredError(LLMError, NotImplementedError):
    """Live extraction is not configured (missing key, model or provider).

    Also a NotImplementedError so callers written for the starter, which treated
    "no live provider yet" that way, keep behaving the same.
    """


class ProviderError(LLMError):
    """The provider was reachable in principle but the call failed."""


class LLMClient(Protocol):
    """What extraction needs from a provider; tests supply a fake."""

    model: str

    def complete(self, messages: list[dict[str, str]]) -> str:
        """Return the assistant message text for a chat conversation."""


_HTTP_HINTS = {
    400: "bad request; the model may not support JSON mode or the input is too large",
    401: "authentication failed; check GROQ_API_KEY",
    403: "access denied; check the key's permissions",
    404: f"model or endpoint not found; check GROQ_MODEL against {GROQ_MODELS_URL}",
    413: "request too large; lower the chunk size",
    429: "rate limit reached; wait and try again or use a smaller paper",
}


class GroqClient:
    """Minimal Groq chat-completions client that asks for a JSON object."""

    def __init__(self, api_key: str, model: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS,
                 url: str = GROQ_CHAT_URL):
        if not api_key or not api_key.strip():
            raise ProviderNotConfiguredError(
                "GROQ_API_KEY is not set. Live extraction needs a Groq API key in the "
                "environment; the offline demo does not.")
        if not model or not model.strip():
            raise ProviderNotConfiguredError(
                "GROQ_MODEL is not set. Choose a current model from "
                f"{GROQ_MODELS_URL} and set GROQ_MODEL; no model is hardcoded.")
        self._api_key = api_key.strip()
        self.model = model.strip()
        self._timeout = timeout
        self._url = url

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "GroqClient":
        env = os.environ if env is None else env
        provider = (env.get("LLM_PROVIDER") or "groq").strip().lower()
        if provider != "groq":
            raise ProviderNotConfiguredError(
                f"LLM_PROVIDER={provider!r} is not supported; only 'groq' is implemented.")
        return cls(env.get("GROQ_API_KEY", ""), env.get("GROQ_MODEL", ""))

    def complete(self, messages: list[dict[str, str]]) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        request = urllib.request.Request(
            self._url, data=body, method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                # Some API gateways reject Python's default user agent.
                "User-Agent": "research-agent-student-project/0.1",
            })
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:  # must precede URLError (its parent)
            raise ProviderError(
                f"Groq returned HTTP {exc.code}: "
                f"{_HTTP_HINTS.get(exc.code, 'request failed')}{_error_detail(exc)}") from None
        except urllib.error.URLError as exc:
            raise ProviderError(f"Could not reach Groq: {exc.reason}") from None
        except (TimeoutError, OSError) as exc:
            raise ProviderError(f"Network error while calling Groq: {type(exc).__name__}") from None
        except ValueError:
            raise ProviderError("Groq returned a response that is not valid JSON.") from None
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("Groq response had an unexpected shape.") from None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Groq returned an empty message.")
        return content


def _error_detail(exc: urllib.error.HTTPError) -> str:
    """Short provider message, if the error body has one. Never includes headers."""
    try:
        data = json.loads(exc.read().decode("utf-8"))
        message = data["error"]["message"]
    except Exception:  # best effort only; the status code is already reported
        return ""
    return f" ({str(message)[:200]})" if message else ""
