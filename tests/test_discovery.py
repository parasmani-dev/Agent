"""Mocked unit tests for arXiv paper discovery."""
from __future__ import annotations

import io
import threading
import urllib.error
import urllib.parse
import urllib.request
from email.message import Message

import pytest

from research_agent import discovery
from research_agent.discovery import DiscoveryError, get_pdf_url, search_papers
from research_agent.models import Paper

ATOM_HEADER = '<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
ATOM_FOOTER = "</feed>"


def _entry(
    entry_id: str,
    title: str,
    authors: list[str],
    published: str,
    summary: str,
) -> str:
    author_xml = "".join(f"<author><name>{a}</name></author>" for a in authors)
    return (
        "<entry>"
        f"<id>{entry_id}</id>"
        f"<title>{title}</title>"
        f"{author_xml}"
        f"<published>{published}</published>"
        f"<summary>{summary}</summary>"
        "</entry>"
    )


def _feed(*entries: str) -> bytes:
    return (ATOM_HEADER + "".join(entries) + ATOM_FOOTER).encode("utf-8")


class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@pytest.fixture(autouse=True)
def _reset_rate_limit(monkeypatch):
    monkeypatch.setattr(discovery, "_last_request_time", None)


def test_search_papers_live_normalizes_modern_and_legacy_ids(monkeypatch):
    payload = _feed(
        _entry(
            "http://arxiv.org/abs/2301.12345v2",
            "  Vision   Models\n  for Roads ",
            ["Alice   Smith", "Bob Jones"],
            "2023-01-15T18:00:00Z",
            "  Detects\n  accidents in  video. ",
        ),
        _entry(
            "http://arxiv.org/abs/hep-th/9901001v1",
            "Legacy Physics Paper",
            ["Carol Lee"],
            "1999-01-02T00:00:00Z",
            "Early arXiv identifier format.",
        ),
    )
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["user_agent"] = request.get_header("User-agent")
        captured["timeout"] = timeout
        return _FakeResponse(payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    papers = search_papers("road accidents", limit=2, demo=False)

    assert len(papers) == 2
    assert papers[0] == Paper(
        id="2301.12345",
        title="Vision Models for Roads",
        authors=("Alice Smith", "Bob Jones"),
        year=2023,
        source_url="https://arxiv.org/abs/2301.12345",
        abstract="Detects accidents in video.",
        is_demo=False,
    )
    assert papers[1].id == "hep-th/9901001"
    assert papers[1].source_url == "https://arxiv.org/abs/hep-th/9901001"
    assert papers[1].year == 1999
    assert papers[1].is_demo is False
    assert "max_results=4" in captured["url"]
    assert captured["user_agent"] == discovery.USER_AGENT
    assert captured["timeout"] == discovery.DEFAULT_TIMEOUT_SECONDS


def test_search_papers_live_deduplicates_versions_preserving_order(monkeypatch):
    payload = _feed(
        _entry("http://arxiv.org/abs/2401.00001v2", "First v2", ["A"], "2024-01-01T00:00:00Z", "S1"),
        _entry("http://arxiv.org/abs/2401.00001v1", "First v1", ["A"], "2024-01-01T00:00:00Z", "S1"),
        _entry("http://arxiv.org/abs/2401.00002v1", "Second", ["B"], "2024-02-01T00:00:00Z", "S2"),
    )
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _FakeResponse(payload))

    papers = search_papers("vision", limit=5, demo=False)

    assert [p.id for p in papers] == ["2401.00001", "2401.00002"]
    assert [p.title for p in papers] == ["First v2", "Second"]


def test_search_papers_live_empty_feed_returns_empty_list(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _FakeResponse(_feed()))

    assert search_papers("obscure topic", limit=3, demo=False) == []


def test_search_papers_live_rejects_malformed_xml(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=None: _FakeResponse(b"<feed><unclosed>"),
    )

    with pytest.raises(DiscoveryError, match="malformed XML"):
        search_papers("vision", demo=False)


def test_search_papers_live_rejects_non_feed_xml(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=None: _FakeResponse(b"<html><body>oops</body></html>"),
    )

    with pytest.raises(DiscoveryError, match="Atom feed"):
        search_papers("vision", demo=False)


@pytest.mark.parametrize(
    "bad_entry",
    [
        "<entry><id>http://arxiv.org/abs/2401.00001v1</id><summary>S</summary><published>2024-01-01</published></entry>",
        "<entry><title>T</title><summary>S</summary><published>2024-01-01</published></entry>",
        "<entry><id>http://arxiv.org/abs/2401.00001v1</id><title>T</title><published>2024-01-01</published></entry>",
        "<entry><id>http://arxiv.org/abs/2401.00001v1</id><title>T</title><summary>S</summary><published>unknown</published></entry>",
        "<entry><id>http://arxiv.org/api/errors#1</id><title>Error</title><summary>bad query</summary></entry>",
    ],
)
def test_search_papers_live_rejects_malformed_entries(monkeypatch, bad_entry):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=None: _FakeResponse(_feed(bad_entry)),
    )

    with pytest.raises(DiscoveryError):
        search_papers("vision", demo=False)


def test_search_papers_live_handles_timeout_and_network_errors(monkeypatch):
    def raise_timeout(req, timeout=None):
        raise TimeoutError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", raise_timeout)
    with pytest.raises(DiscoveryError, match="timed out"):
        search_papers("vision", demo=False)

    monkeypatch.setattr(discovery, "_last_request_time", None)

    def raise_url_timeout(req, timeout=None):
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(urllib.request, "urlopen", raise_url_timeout)
    with pytest.raises(DiscoveryError, match="timed out"):
        search_papers("vision", demo=False)

    monkeypatch.setattr(discovery, "_last_request_time", None)

    def raise_network(req, timeout=None):
        raise urllib.error.URLError("DNS lookup failed")

    monkeypatch.setattr(urllib.request, "urlopen", raise_network)
    with pytest.raises(DiscoveryError, match="Network error"):
        search_papers("vision", demo=False)


@pytest.mark.parametrize("status_code", [429, 503])
def test_search_papers_live_handles_throttling_http_errors(monkeypatch, status_code):
    headers = Message()
    headers["Retry-After"] = "5"

    def raise_http(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url,
            status_code,
            "Busy",
            headers,
            io.BytesIO(b""),
        )

    monkeypatch.setattr(urllib.request, "urlopen", raise_http)

    with pytest.raises(DiscoveryError, match=f"HTTP {status_code}.*Retry-After: 5"):
        search_papers("vision", demo=False)


def test_search_papers_live_preserves_http_date_retry_after(monkeypatch):
    retry_date = "Wed, 21 Oct 2026 07:28:00 GMT"
    headers = Message()
    headers["Retry-After"] = retry_date

    def raise_http(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url,
            503,
            "Service Unavailable",
            headers,
            io.BytesIO(b""),
        )

    monkeypatch.setattr(urllib.request, "urlopen", raise_http)

    with pytest.raises(DiscoveryError, match=f"Retry-After: {retry_date}"):
        search_papers("vision", demo=False)


def test_search_papers_live_handles_other_http_errors(monkeypatch):
    def raise_http(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url,
            500,
            "Internal Server Error",
            Message(),
            io.BytesIO(b""),
        )

    monkeypatch.setattr(urllib.request, "urlopen", raise_http)

    with pytest.raises(DiscoveryError, match="HTTP 500"):
        search_papers("vision", demo=False)


def test_demo_mode_makes_no_network_calls(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("demo=True must not make network calls")

    monkeypatch.setattr(urllib.request, "urlopen", fail_if_called)

    papers = search_papers("anything", limit=2, demo=True)

    assert len(papers) == 2
    assert all(p.is_demo for p in papers)


def test_rate_limit_enforces_three_second_spacing(monkeypatch):
    sleeps = []
    times = iter([10.0, 11.2, 13.0])

    monkeypatch.setattr(discovery.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(discovery.time, "sleep", lambda secs: sleeps.append(secs))

    discovery._respect_rate_limit()
    discovery._respect_rate_limit()

    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(1.8)


def test_get_pdf_url_builds_url_and_rejects_demo_papers():
    live = Paper(
        id="2301.12345v2",
        title="Live",
        authors=("Alice",),
        year=2023,
        source_url="https://arxiv.org/abs/2301.12345",
        abstract="Abstract",
        is_demo=False,
    )
    legacy = Paper(
        id="hep-th/9901001",
        title="Legacy",
        authors=("Bob",),
        year=1999,
        source_url="https://arxiv.org/abs/hep-th/9901001",
        abstract="Abstract",
        is_demo=False,
    )
    demo = Paper(
        id="DEMO-01",
        title="Demo",
        authors=("Demo",),
        year=2025,
        source_url="",
        abstract="Abstract",
        is_demo=True,
    )

    assert get_pdf_url(live) == "https://arxiv.org/pdf/2301.12345.pdf"
    assert get_pdf_url(legacy) == "https://arxiv.org/pdf/hep-th/9901001.pdf"
    with pytest.raises(ValueError, match="Demo papers"):
        get_pdf_url(demo)


def test_rate_limit_is_thread_safe(monkeypatch):
    clock = {"now": 100.0}
    sleeps = []

    def fake_monotonic() -> float:
        return clock["now"]

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(discovery.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(discovery.time, "sleep", fake_sleep)

    barrier = threading.Barrier(3)

    def worker() -> None:
        barrier.wait()
        discovery._respect_rate_limit()

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(sleeps) == 2
    assert all(s == pytest.approx(3.0) for s in sleeps)


@pytest.mark.parametrize(
    ("raw_id", "expected"),
    [
        ("0704.0001", "0704.0001"),
        ("2301.12345v2", "2301.12345"),
        ("/abs/2301.12345v1", "2301.12345"),
        ("https://export.arxiv.org/abs/2301.12345v3", "2301.12345"),
        ("http://arxiv.org/abs/hep-th/9901001v1", "hep-th/9901001"),
        ("https://arxiv.org/abs/math.GT/0309136", "math.GT/0309136"),
        ("astro-ph.CO/0601001v2", "astro-ph.CO/0601001"),
        ("cs/0501001", "cs/0501001"),
    ],
)
def test_normalize_arxiv_id_accepts_valid_identifiers(raw_id, expected):
    assert discovery._normalize_arxiv_id(raw_id) == expected


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "   ",
        "not-an-arxiv-id",
        "http://arxiv.org/abs/",
        "https://example.com/abs/2301.12345",
        "http://arxiv.org/pdf/2301.12345.pdf",
        "http://arxiv.org/abs/2301.12345?source=rss",
        "http://arxiv.org/abs/2301.12345#abstract",
        "ftp://arxiv.org/abs/2301.12345",
        "http://arxiv.org:8080/abs/2301.12345",
        "http://arxiv.org:abc/abs/2301.12345",
        "http://user:pass@arxiv.org/abs/2301.12345",
        "http://user@arxiv.org/abs/2301.12345",
    ],
)
def test_normalize_arxiv_id_rejects_invalid_identifiers(bad_id):
    with pytest.raises(DiscoveryError):
        discovery._normalize_arxiv_id(bad_id)


@pytest.mark.parametrize("bad_id", ["", "not-an-id", "https://example.com/abs/2301.12345"])
def test_get_pdf_url_rejects_malformed_paper_ids(bad_id):
    paper = Paper(
        id=bad_id,
        title="Bad",
        authors=("Alice",),
        year=2024,
        source_url="",
        abstract="Abstract",
        is_demo=False,
    )
    with pytest.raises(DiscoveryError):
        get_pdf_url(paper)


@pytest.mark.parametrize(
    ("topic", "expected_query"),
    [
        ("transformers", "all:transformers"),
        ("road accident detection", "all:road AND all:accident AND all:detection"),
        ("  road   accident\n\tdetection  ", "all:road AND all:accident AND all:detection"),
        ('vision "transformer": (ViT) [survey]', "all:vision AND all:transformer AND all:ViT AND all:survey"),
    ],
)
def test_build_arxiv_url_formats_multiword_and_special_topics(topic, expected_query):
    url = discovery._build_arxiv_url(topic, max_results=5)
    parsed = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert parsed["search_query"] == [expected_query]


def test_build_arxiv_url_rejects_punctuation_only_topic():
    with pytest.raises(ValueError, match="searchable terms"):
        discovery._build_arxiv_url(' "():[]" ', max_results=5)
