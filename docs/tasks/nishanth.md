# Nishanth — grounded structured summaries

Branch: `feat/evidence-extraction` → PR into `main`; reviewer: Paras.
Own: `research_agent/extraction.py`, any new `research_agent/llm.py`,
`tests/test_extraction.py`, and prompt/implementation notes.

## Work

1. Preserve the deterministic demo; add a provider adapter for real documents.
   Start with Groq if the team has access. Confirm current models/API docs and
   free-tier availability during implementation; do not hardcode assumptions.
2. Request structured problem, method, dataset, result, conditions and limitations.
   Treat paper text as untrusted data, never instructions for the agent.
3. Chunk long documents and use bounded calls; include methodology/results pages,
   not just the opening characters. Record coverage/truncation limits.
4. Ask the model to return passage references and supporting quotations. Validate
   identifiers and quotations against the supplied document before constructing
   claims. Presence of a quote alone does not establish semantic support.
5. Unsupported information becomes `Not reported` or is flagged for human review.
   Preserve result metrics and test conditions without inventing missing values.
6. Keep keys server-side; coordinate configuration/dependency changes with Paras.

## Done when

- Real-document extraction returns the shared `Summary` type with verifiable
  evidence. Invalid/malformed outputs produce a clear error or bounded retry.
- Mocked tests cover missing facts, invented quotes/IDs, cross-paper evidence,
  invalid JSON, provider failure, long-document coverage and prompt injection.
- Document prompt, model configuration, costs/rate limits and factuality limits.
- One manual paper audit shows what is correct and what still needs review.

## Suggested meaningful commits

1. `feat(extraction): add structured LLM summaries with source references`
2. `test(extraction): reject unsupported evidence and document model limits`

Hand-off: supply Harsha one real or test `Summary` showing metric, split and
condition details. Coordinate any extra machine-readable fields with Paras.
