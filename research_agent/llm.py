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
import math
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import urllib.error
import urllib.request
from typing import Mapping, Protocol

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
DEFAULT_TIMEOUT_SECONDS = 60
MAX_HTTP_ATTEMPTS = 3
MAX_RETRY_WAIT_SECONDS = 60
MAX_COMPLETION_TOKENS = 2048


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
                 url: str = GROQ_CHAT_URL, max_attempts: int = MAX_HTTP_ATTEMPTS,
                 max_retry_wait: float = MAX_RETRY_WAIT_SECONDS,
                 reasoning_effort: str | None = None):
        if not api_key or not api_key.strip():
            raise ProviderNotConfiguredError(
                "GROQ_API_KEY is not set. Live extraction needs a Groq API key in the "
                "environment; the offline demo does not.")
        if not model or not model.strip():
            raise ProviderNotConfiguredError(
                "GROQ_MODEL is not set. Choose a current model from "
                f"{GROQ_MODELS_URL} and set GROQ_MODEL; no model is hardcoded.")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be an integer between 1 and 3.")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive.")
        if not math.isfinite(max_retry_wait) or not 0 <= max_retry_wait <= 60:
            raise ValueError("max_retry_wait must be between 0 and 60 seconds.")
        if reasoning_effort not in (None, "low", "medium", "high", "none"):
            raise ValueError("Unsupported reasoning effort setting.")
        self._reasoning_effort = reasoning_effort
        self._max_attempts = max_attempts
        self._max_retry_wait = max_retry_wait
        self.request_count = 0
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
        return cls(env.get("GROQ_API_KEY", ""), env.get("GROQ_MODEL", ""),
                   reasoning_effort=env.get("GROQ_REASONING_EFFORT") or None)

    def complete(self, messages: list[dict[str, str]]) -> str:
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "max_completion_tokens": MAX_COMPLETION_TOKENS,
        }
        if self._reasoning_effort is not None:
            params["reasoning_effort"] = self._reasoning_effort
        body = json.dumps(params).encode("utf-8")
        request = urllib.request.Request(
            self._url, data=body, method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                # Some API gateways reject Python's default user agent.
                "User-Agent": "research-agent-student-project/0.1",
            })
        for attempt in range(1, self._max_attempts + 1):
            self.request_count += 1
            try:
                with urllib.request.urlopen(request, timeout=self._timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                # Inspect only for retry classification. Never echo provider bodies:
                # they may contain the prompt, a credential, or generated text.
                json_failure = _json_validation_failure(exc) if exc.code == 400 else False
                retryable = exc.code in (429, 502, 503, 504) or json_failure
                delay = _retry_delay(exc.headers, attempt, rate_limited=exc.code == 429)
                status = exc.code
                exc.close()
                if retryable and attempt < self._max_attempts:
                    if delay > self._max_retry_wait:
                        raise ProviderError(
                            f"Groq returned HTTP {status}; Retry-After exceeds the "
                            f"{self._max_retry_wait:g}s automatic wait budget. Wait and retry "
                            "later, or use smaller chunks/a model with sufficient quota."
                        ) from None
                    time.sleep(delay)
                    continue
                reason = "JSON generation failed" if json_failure else _HTTP_HINTS.get(status, "request failed")
                raise ProviderError(
                    f"Groq returned HTTP {status}: {reason} (after {attempt} request(s))."
                ) from None
            except urllib.error.URLError:
                raise ProviderError("Could not reach Groq; check the network and retry.") from None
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


def _json_validation_failure(exc: urllib.error.HTTPError) -> bool:
    """Only a generation/JSON validation failure makes HTTP 400 retryable."""
    try:
        error = json.loads(exc.read(8192).decode("utf-8")).get("error", {})
        return (error.get("code") == "json_validate_failed"
                or "failed to validate json" in str(error.get("message", "")).casefold())
    except (ValueError, OSError, AttributeError, TypeError):
        return False


def _retry_delay(headers, attempt: int, *, rate_limited: bool = False) -> float:
    """Respect numeric or HTTP-date Retry-After; use bounded exponential fallback."""
    raw = headers.get("Retry-After") if headers else None
    if raw is None and headers:
        raw = headers.get("retry-after")
    if raw:
        try:
            delay = float(raw)
            if math.isfinite(delay) and delay >= 0:
                return delay
        except (ValueError, TypeError):
            try:
                when = parsedate_to_datetime(raw)
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                pass
    if rate_limited and headers:
        # Some gateways omit Retry-After but retain Groq reset durations. Token
        # reset is time to replenish the bucket, not proof a full request will fit.
        resets = [headers.get("x-ratelimit-reset-tokens")]
        if headers.get("x-ratelimit-remaining-requests") == "0":
            resets.append(headers.get("x-ratelimit-reset-requests"))
        seconds = [_duration_seconds(value) for value in resets]
        valid = [value for value in seconds if value is not None]
        if valid:
            return max(valid) + 0.1  # avoid retrying on the reset boundary
    return float(2 ** (attempt - 1))


def _duration_seconds(value: str | None) -> float | None:
    if not value or not re.fullmatch(r"(?:\d+(?:\.\d+)?(?:ms|s|m|h))+", value):
        return None
    units = {"ms": .001, "s": 1, "m": 60, "h": 3600}
    return sum(float(number) * units[unit]
               for number, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value))
