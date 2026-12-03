"""Shared contracts. Changes here require the team lead's review."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Paper:
    id: str
    title: str
    authors: tuple[str, ...]
    year: int
    source_url: str
    abstract: str
    is_demo: bool = False


@dataclass(frozen=True)
class Passage:
    paper_id: str
    page: int
    text: str

    def __post_init__(self):
        if self.page < 1 or not self.text.strip():
            raise ValueError("Passages need a positive page number and non-empty text.")


@dataclass(frozen=True)
class Document:
    paper: Paper
    passages: tuple[Passage, ...]
    source_kind: str  # synthetic_full_text, full_text, or abstract_only

    def __post_init__(self):
        if any(p.paper_id != self.paper.id for p in self.passages):
            raise ValueError("Every passage must belong to its document's paper.")


@dataclass(frozen=True)
class Claim:
    field: str
    value: str
    evidence: tuple[Passage, ...]


@dataclass(frozen=True)
class Summary:
    paper: Paper
    source_kind: str
    claims: tuple[Claim, ...]

    def __post_init__(self):
        for claim in self.claims:
            if claim.value != "Not reported" and not claim.evidence:
                raise ValueError("Reported claims require evidence.")
            if any(p.paper_id != self.paper.id for p in claim.evidence):
                raise ValueError("Claim evidence must belong to the summarized paper.")

    def get(self, field: str) -> str:
        return next((c.value for c in self.claims if c.field == field), "Not reported")
