"""Team lead owns orchestration and integration."""
from dataclasses import dataclass

from research_agent.discovery import search_papers
from research_agent.extraction import summarize_paper
from research_agent.models import Paper, Summary
from research_agent.reader import read_demo
from research_agent.synthesis import compare_papers, comparison_notes, write_review


@dataclass(frozen=True)
class RunResult:
    summaries: list[Summary]
    comparison: list[dict[str, str]]
    notes: list[str]
    review: str


def run_demo(topic: str, papers: list[Paper] | None = None) -> RunResult:
    selected = search_papers(topic) if papers is None else papers
    summaries = [summarize_paper(read_demo(p)) for p in selected]
    return RunResult(summaries, compare_papers(summaries), comparison_notes(summaries),
                     write_review(topic, summaries))
