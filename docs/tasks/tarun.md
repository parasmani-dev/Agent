# Tarun — paper discovery

Branch: `feat/paper-discovery` → PR into `main`; reviewer: Paras.
Own: `research_agent/discovery.py`, `tests/test_discovery.py`, and this task's
implementation notes. Do not edit the UI, reader, models or shared requirements.

## Work

1. Implement `demo=False` using arXiv's official API; keep demo mode offline.
2. Parse real title, authors, year, abstract, canonical source URL and stable ID
   into `Paper`. Add a helper for the actual open PDF URL for Tanmay if needed.
3. Validate query/limit, deduplicate versioned IDs, respect service rate limits,
   set timeouts and provide actionable errors for throttling/network failures.
4. Add Semantic Scholar only after arXiv works; it is an optional second source.
   Review current official API docs rather than guessing endpoints or quotas.

## Done when

- A live query returns actual metadata and links; empty results stay empty.
- Demo and live paths cannot be confused; no fabricated fallback records.
- Mocked tests cover valid results, duplicate versions, empty results, malformed
  responses, timeouts and rate limiting. No live calls in normal CI.
- PR includes a manual query example, source links, and remaining limitations.

## Suggested meaningful commits

1. `feat(discovery): implement arXiv search and normalized records`
2. `test(discovery): cover API failures and document search limitations`

Hand-off: show Paras and Tanmay an example `Paper` and where its PDF URL comes
from. Do not claim that arXiv covers every research discipline.
