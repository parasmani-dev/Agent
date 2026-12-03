"""Tarun owns discovery. Synthetic search and live arXiv search."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from research_agent.models import Paper

FIXTURE = Path(__file__).resolve().parent.parent / "data" / "demo_papers.json"

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
DEFAULT_TIMEOUT_SECONDS = 15.0
MIN_REQUEST_INTERVAL_SECONDS = 3.0
USER_AGENT = (
    "ResearchPaperSummariser/0.1 "
    "(student-project; https://github.com/parasmani-dev/Agent)"
)

_VERSION_SUFFIX_RE = re.compile(r"v\d+$")
_MODERN_ID_RE = re.compile(r"^\d{4}\.\d{4,5}$")
_LEGACY_ID_RE = re.compile(r"^[a-z-]+(?:\.[A-Za-z-]+)?/\d{7}$")
_QUERY_UNSAFE_RE = re.compile(r'["():\[\]]+')
_YEAR_RE = re.compile(r"^(\d{4})\b")
_rate_limit_lock = threading.Lock()
_last_request_time: float | None = None


class DiscoveryError(RuntimeError):
    """Raised when live paper discovery fails."""


def fixture_records() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def search_papers(topic: str, limit: int = 5, *, demo: bool = True) -> list[Paper]:
    """Return synthetic fixtures or live arXiv results for a topic.

    Demo records intentionally stay fixed regardless of topic. Never present them
    as actual search results or create URLs/DOIs for them.
    """
    if not topic.strip():
        raise ValueError("Enter a research topic.")
    if not 1 <= limit <= 10:
        raise ValueError("Choose between 1 and 10 papers.")
    if demo:
        return [
            Paper(**{**r["paper"], "authors": tuple(r["paper"]["authors"])})
            for r in fixture_records()
        ][:limit]
    return _search_arxiv(topic, limit)


def get_pdf_url(paper: Paper) -> str:
    """Return the canonical open-access arXiv PDF URL for a live paper."""
    if paper.is_demo:
        raise ValueError("Demo papers do not have a live PDF URL.")
    paper_id = _normalize_arxiv_id(paper.id)
    return f"https://arxiv.org/pdf/{paper_id}.pdf"


def _search_arxiv(
    topic: str,
    limit: int,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> list[Paper]:
    max_results = min(limit * 2, 20)
    url = _build_arxiv_url(topic, max_results)
    xml_bytes = _fetch_arxiv_feed(url, timeout=timeout)
    return _parse_arxiv_feed(xml_bytes, limit=limit)


def _build_arxiv_url(topic: str, max_results: int) -> str:
    cleaned = _QUERY_UNSAFE_RE.sub(" ", _collapse_ws(topic))
    terms = [term for term in cleaned.split() if term]
    if not terms:
        raise ValueError("Enter a research topic with searchable terms.")
    search_query = " AND ".join(f"all:{term}" for term in terms)
    params = urllib.parse.urlencode(
        {
            "search_query": search_query,
            "start": 0,
            "max_results": max_results,
            "sortBy": "relevance",
        }
    )
    return f"{ARXIV_API_URL}?{params}"


def _respect_rate_limit(
    min_interval: float = MIN_REQUEST_INTERVAL_SECONDS,
) -> None:
    global _last_request_time
    with _rate_limit_lock:
        if _last_request_time is not None:
            elapsed = time.monotonic() - _last_request_time
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)
        _last_request_time = time.monotonic()


def _fetch_arxiv_feed(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> bytes:
    _respect_rate_limit()
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/atom+xml, application/xml;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (429, 503):
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            retry_value = retry_after.strip() if retry_after else ""
            hint = f" Retry-After: {retry_value}." if retry_value else ""
            raise DiscoveryError(
                f"arXiv API rate-limited or unavailable (HTTP {exc.code}).{hint}"
            ) from exc
        raise DiscoveryError(
            f"arXiv API returned HTTP {exc.code}: {exc.reason}"
        ) from exc
    except TimeoutError as exc:
        raise DiscoveryError(
            f"arXiv API request timed out after {timeout}s."
        ) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise DiscoveryError(
                f"arXiv API request timed out after {timeout}s."
            ) from exc
        raise DiscoveryError(f"Network error contacting arXiv: {exc.reason}") from exc
    except OSError as exc:
        raise DiscoveryError(f"Network error contacting arXiv: {exc}") from exc


def _parse_arxiv_feed(xml_bytes: bytes, *, limit: int) -> list[Paper]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise DiscoveryError("arXiv returned malformed XML.") from exc

    if root.tag != f"{{{ATOM_NS['atom']}}}feed":
        raise DiscoveryError("arXiv response is not an Atom feed.")

    papers: list[Paper] = []
    seen_ids: set[str] = set()
    for entry in root.findall("atom:entry", ATOM_NS):
        paper = _parse_entry(entry)
        if paper.id in seen_ids:
            continue
        seen_ids.add(paper.id)
        papers.append(paper)
        if len(papers) >= limit:
            break
    return papers


def _parse_entry(entry: ET.Element) -> Paper:
    raw_title = _require_text(entry, "atom:title", "title")
    title = _collapse_ws(raw_title)
    raw_summary = _require_text(entry, "atom:summary", "summary")
    abstract = _collapse_ws(raw_summary)

    if title.lower() == "error":
        raise DiscoveryError(f"arXiv API error: {abstract}")

    raw_id = _require_text(entry, "atom:id", "id")
    paper_id = _normalize_arxiv_id(raw_id)
    authors = tuple(
        _collapse_ws(name.text)
        for name in entry.findall("atom:author/atom:name", ATOM_NS)
        if name.text and name.text.strip()
    )
    year = _parse_year(entry)
    source_url = f"https://arxiv.org/abs/{paper_id}"
    return Paper(
        id=paper_id,
        title=title,
        authors=authors,
        year=year,
        source_url=source_url,
        abstract=abstract,
        is_demo=False,
    )


def _require_text(parent: ET.Element, path: str, label: str) -> str:
    node = parent.find(path, ATOM_NS)
    if node is None or not node.text or not node.text.strip():
        raise DiscoveryError(f"Malformed arXiv entry: missing {label}.")
    return node.text


def _parse_year(entry: ET.Element) -> int:
    for tag in ("atom:published", "atom:updated"):
        node = entry.find(tag, ATOM_NS)
        if node is not None and node.text:
            match = _YEAR_RE.match(node.text.strip())
            if match:
                return int(match.group(1))
    raise DiscoveryError("Malformed arXiv entry: missing or invalid publication year.")


def _normalize_arxiv_id(raw_id: str) -> str:
    candidate = raw_id.strip()
    if not candidate or "?" in candidate or "#" in candidate:
        raise DiscoveryError(f"Malformed arXiv identifier: {raw_id!r}")
    if "://" in candidate:
        parsed = urllib.parse.urlsplit(candidate)
        if parsed.scheme not in ("http", "https"):
            raise DiscoveryError(f"Malformed arXiv identifier: {raw_id!r}")
        try:
            port = parsed.port
        except ValueError as exc:
            raise DiscoveryError(f"Malformed arXiv URL port: {raw_id!r}") from exc
        if parsed.username is not None or parsed.password is not None or port is not None:
            raise DiscoveryError(f"Unsupported arXiv URL authority: {raw_id!r}")
        if parsed.hostname not in ("arxiv.org", "export.arxiv.org"):
            raise DiscoveryError(f"Unsupported arXiv host in identifier: {raw_id!r}")
        if not parsed.path.startswith("/abs/"):
            raise DiscoveryError(f"Malformed arXiv URL path: {raw_id!r}")
        candidate = parsed.path[len("/abs/"):]
    elif candidate.startswith("/abs/"):
        candidate = candidate[len("/abs/"):]
    candidate = candidate.rstrip("/")
    paper_id = _strip_version(candidate)
    if not (_MODERN_ID_RE.match(paper_id) or _LEGACY_ID_RE.match(paper_id)):
        raise DiscoveryError(f"Malformed arXiv identifier: {raw_id!r}")
    return paper_id


def _strip_version(paper_id: str) -> str:
    return _VERSION_SUFFIX_RE.sub("", paper_id)


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())
