# Tool contracts, version 1

Paras owns `research_agent/models.py`. Keep these contracts stable while four
feature branches are open. Add fields only through a coordinated lead PR.

## Paper

`id`, `title`, `authors` (tuple), `year` (integer), `source_url`, `abstract`,
`is_demo` (boolean). IDs must be stable within a run. Preserve source metadata;
never generate publication URLs, authors or DOIs with an LLM. Unknown year
representation needs a coordinated schema change; do not silently invent one.

## Document and Passage

`Document(paper, passages, source_kind)`. Each passage has `paper_id`, a 1-based
`page`, and `text`. Supported source kinds are `synthetic_full_text`, `full_text`,
and `abstract_only`. Abstract-only evidence must be labelled in the interface;
page 1 in an abstract container must not be represented as PDF page 1. Before
adding abstract fallback, coordinate a nullable PDF page or locator-kind field
with Paras. The starter intentionally has no abstract fallback.

## Summary and Claim

`Summary(paper, source_kind, claims)`. Each `Claim(field, value, evidence)` has
one of: problem, method, dataset, result, conditions, limitations.
Unknown values are exactly `Not reported`, with no evidence. Otherwise require
passages from the same paper and check that they support the statement. The
baseline dataclass validates presence and paper ownership only, not meaning.

`conditions` should include available split, metric definition, sample size,
testing environment and protocol details. Preserve the metric name in `result`.
If machine-readable metric/split fields become necessary, propose a schema
change rather than independently changing the return shape.

## Stable entry points

| Module | Entry point | Returns |
|---|---|---|
| discovery | `search_papers(topic, limit=5, *, demo=True)` | `list[Paper]` |
| reader | `read_demo(paper)` / `read_pdf(path, paper)` | `Document` |
| extraction | `summarize_paper(document)` | `Summary` |
| synthesis | `compare_papers(summaries)` | `list[dict[str, str]]` |
| synthesis | `comparison_notes(summaries)` | `list[str]` |
| synthesis | `write_review(topic, summaries)` | Markdown `str` |

Introduce network download and provider helpers as additional functions without
breaking these entry points. Coordinate configuration injection with Paras.
Use explicit actionable exceptions for live failures; do not substitute demo
fixtures or invented values. Do not swallow errors or return success silently.

## Boundary fixtures

Use the committed synthetic fixture for offline integration. Each member adds
their own small test fixtures in `tests/fixtures/<module>/` if needed. Avoid
copying copyrighted full papers into the repository. Mock HTTP and LLM calls
in unit tests. Manual live checks must record the actual source and date.
