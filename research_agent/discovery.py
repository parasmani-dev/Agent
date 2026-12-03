"""Tarun owns discovery. Synthetic search is the starter implementation."""
import json
from pathlib import Path

from research_agent.models import Paper

FIXTURE = Path(__file__).resolve().parent.parent / "data" / "demo_papers.json"


def fixture_records() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def search_papers(topic: str, limit: int = 5, *, demo: bool = True) -> list[Paper]:
    """Return synthetic fixtures; live API discovery is Tarun's first milestone.

    Demo records intentionally stay fixed regardless of topic. Never present them
    as actual search results or create URLs/DOIs for them.
    """
    if not topic.strip():
        raise ValueError("Enter a research topic.")
    if not 1 <= limit <= 10:
        raise ValueError("Choose between 1 and 10 papers.")
    if not demo:
        raise NotImplementedError("Live paper discovery is not implemented in this starter.")
    return [Paper(**{**r["paper"], "authors": tuple(r["paper"]["authors"])})
            for r in fixture_records()][:limit]
