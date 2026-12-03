# Tanmay — PDF reading and evidence passages

Branch: `feat/pdf-reader` → PR into `main`; reviewer: Paras.
Own: `research_agent/reader.py`, `tests/test_reader.py`, module-specific fixtures
and implementation notes. Do not edit discovery, models, UI or requirements.

## Work

1. Extend the local reader with clear corrupt/encrypted/empty PDF errors and
   manageable page/size limits. Preserve 1-based page numbers.
2. Add a separate helper to download open PDFs from verified paper metadata.
   Require HTTPS, validate redirects/hosts, enforce timeouts and streamed size
   limits, and reject non-PDF responses. Do not fetch arbitrary user URLs.
3. Split long pages into passages while retaining page attribution. Coordinate
   chunk IDs/locators with Paras and Nishanth before changing shared contracts.
4. Flag scanned PDFs and table extraction limits. OCR is optional, not a blocker.
   Never silently treat an abstract as full text.

## Done when

- A small local text PDF returns the right page evidence.
- Tests cover multi-page extraction, empty/scanned, corrupt/encrypted PDFs,
  failed downloads, oversized/non-PDF content and rejected download targets.
- The synthetic demo still works with no downloads or OCR installation.
- Document extraction limitations and provide one manual open-paper check.

## Suggested meaningful commits

1. `feat(reader): add bounded PDF ingestion with page-aware passages`
2. `test(reader): cover unreadable PDFs and download limits`

Hand-off: provide Nishanth a `Document` and show exactly how page numbers map
back to the original PDF. Ask Paras to wire upload/download controls into the UI.
