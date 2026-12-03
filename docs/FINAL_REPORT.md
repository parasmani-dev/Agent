# Final integration and validation record

Date: December 3, 2026. Lead: Paras. Repository: https://github.com/parasmani-dev/Agent.

## Problem and scope

The assistant helps students inspect a small selected corpus, understand structured
notes, compare evaluation conditions, and prepare a cited review. Its contribution
is visible evidence and human control, not a claim of new research or automatic
factual accuracy. The workflow follows the repository's project concept note.

## Architecture and completed integration

The Streamlit app now connects all four merged modules. Tarun's official arXiv
adapter supplies authentic metadata. Tanmay's reader downloads allowed HTTPS arXiv
PDFs or ingests matching uploads with physical page numbers, limits and warnings.
Nishanth's Groq adapter extracts structured claims and returns coverage, rejected
items and semantic/alignment review flags. Harsha's synthesis compares compatible
fields and writes a cited review with real references. The lead-owned pipeline
coordinates per-paper progress/failures and the UI provides corrections and export.

This is a fixed Python tool pipeline, **not model-directed autonomous tool calling**.
It invokes discovery, reader, extraction and synthesis in an explicit order. Groq
provides structured extraction, while comparison and review rendering are local
and deterministic. Shared dataclasses were preserved.

`RunResult` retains documents, extraction reports, reader warnings, failed-paper
records, selected counts, source SHA-256/input provenance and human-edited paper IDs.
`apply_corrections` regenerates summaries/comparison/review from edits with supporting
PDF pages, while retaining the original AI report. It does not mark semantic support
verified. The app resets approval and prepared PDF bytes after edits or input changes.

## Configuration and data flow

Use Python 3.11+ and install requirements-dev.txt (which includes normal app and
PDF dependencies). [Streamlit 1.68](https://pypi.org/project/streamlit/1.68.0/) is the tested minimum for the integrated widgets.
Provider configuration is server-side: process variables override top-level
.streamlit/secrets.toml, which overrides .env. Keys are not browser inputs or part of
reviews, audit JSON, source metadata or logs. Local secrets/output/review checkouts
are ignored by Git.

Discovery/PDF reading and the offline demo need no key. Live extraction sends
selected PDF text to the configured Groq account and consumes its quota. The audit
configuration used openai/gpt-oss-120b with low reasoning; library code does not
hardcode an available model. Account pricing/availability is not guaranteed.

The UI permits 1-5 selected papers, recommending 3-5. Reader limits are 50 MiB and
200 physical pages. The default app extraction budget is eight 6,000-character
sections per paper, adjustable from 1 to 12 sections. Malformed model output and
transport retries are separately bounded; maximum HTTP attempts are therefore
(section_budget + 1) x 2 x 3 per paper for multi-section documents. Coverage and actual request counts are reported.

PDFs are kept only in a temporary directory for the run and removed after success
or failure. Extracted passages remain in that browser session. The audit download
contains the PDF hash/input origin, source metadata, quotes, coverage, original AI
report, human-edited IDs and excluded papers. It never asserts an unaudited claim
is semantically verified.

## Automated verification

**249 tests passed** locally on Python 3.14/Windows after final integration.
GitHub Actions runs the same offline suite on Python 3.11.

Tests include:

- Real metadata parsing/deduplication, empty/malformed results, timeouts and throttling.
- PDF physical pages, blank/scanned/corrupt/encrypted files, size/page limits,
  rejected download hosts/redirects, interrupted downloads and cleanup.
- Exact sent-segment evidence, invented/foreign quotes/pages, numeric quantities,
  PDF line-wraps, malformed JSON, bounded 429/5xx/JSON-400 retries, permanent errors,
  safe provider diagnostics, coverage and mismatched experiment-context flags.
- The full mocked download/upload -> reader -> extraction -> synthesis path,
  temporary-file cleanup, partial/all-paper failures, source hashes and corrections.
- Config precedence and safe errors, live search without a key, analysis configuration,
  explicit review acknowledgement and stale result/PDF invalidation.
- Citation formats/pages, literal source brackets, missing/incompatible fields,
  cautious gaps, embedded fonts, Unicode punctuation/arrow preservation, unsupported
  glyph errors and overlength PDFs without truncation or replacing existing output.

No normal test makes a live provider/search call. Authored synthetic fixtures are
explicitly identified and are not submitted as real-source validation.

## Real-source end-to-end check

Query: `neural machine translation attention`, limit 3, official arXiv live mode.
All three returned records were then downloaded with the controlled reader, read,
extracted with the configured Groq adapter, compared and exported.

| Authentic source | Selected ID | Text sent in quick check |
| --- | --- | --- |
| [Advancing Explainability in Neural Machine Translation](https://arxiv.org/abs/2412.18669) | 2412.18669 | 100% |
| [Interrogating the Explanatory Power of Attention in Neural Machine Translation](https://arxiv.org/abs/1910.00139) | 1910.00139 | 31% |
| [Multilingual Neural Machine Translation for Zero-Resource Languages](https://arxiv.org/abs/1909.07342) | 1909.07342 | 29% |

The smoke check explicitly used **three sections per paper**, below the eight-section
app default, to bound account usage. Outcome: **3/3 papers analyzed, zero paper
failures, 16 HTTP requests** including adapter retries. Each report retained partial
coverage and semantic-review warnings. These are successful tool/integration checks,
**not approval of the generated facts**. Source-audited claims remain a human gate.

Metadata, raw summaries/reports and the unapproved review are under ignored
output/final-validation/. They are not tracked or presented as a final academic
review. The separate real-paper audit and corrected handoff from extraction PR #1
are documented in docs/extraction.md.

## Browser and export checks

Opened the actual localhost app and verified the offline workflow through summary,
review and a prepared PDF download. Switched to live research, confirmed server
configuration detection, searched arXiv, selected an authentic result and inspected
its metadata/source/upload controls and enabled analysis action. Automated AppTest
checks additionally cover failures, review gating and invalidation.

Rendered and visually inspected every page of the integrated synthetic demo and
three-paper live draft exports. With embedded portable fonts, the demo is **one
page** and the live draft is **two pages**, references included. Initial inspection
caught disappearing Unicode hyphens/arrows; export now normalizes those safely and
checks for unsupported glyphs instead of silently losing source text. The page
limit raises an actionable error for longer drafts rather than cutting content.

## Human control and remaining limitations

The app is integrated and runnable. It is not reasonable to label its AI output
perfect. In the extraction source audit, individually real facts were paired across
different experiments. The interface exposes that risk, retains reports and lets
the student correct fields and evidence pages before acknowledging export.

- Quote/numeric presence does not establish semantic entailment or fair comparison.
- arXiv coverage is incomplete; selection is not an exhaustive literature review.
- Long PDFs can be partly read. Not reported means absent from retained evidence,
  not necessarily absent from the source. OCR/chart understanding is not included.
- PDF tables/columns and conservative quote checks can miss genuine facts.
- Abstract-only records are refused until appropriate locator contracts exist.
- Provider quota exhaustion remains an actionable error after bounded retries.
- Uploaded PDFs must match selected metadata; the student verifies that identity.
- Some scripts/glyphs are not covered by the embedded PDF font. Such exports fail
  explicitly; Markdown preserves the source characters.
- Arbitrary-length notes may exceed two pages. The user must shorten field notes
  without discarding evidence or choose Markdown for the complete working draft.

## Individual contributions and history

| Owner | Original PR and outcome | Completion/integration work |
| --- | --- | --- |
| Tarun | [PR #2](https://github.com/parasmani-dev/Agent/pull/2), arXiv search and mocked tests | Tarun resolved the discovery pipeline-test review feedback. |
| Tanmay | [PR #4](https://github.com/parasmani-dev/Agent/pull/4), controlled PDF ingestion/downloads | Tanmay fixed blank/zero-page PDF rejection. |
| Nishanth | [PR #1](https://github.com/parasmani-dev/Agent/pull/1), provider and grounded structured extraction | Paras completed sent-segment validation, retry/normalization fixes, explicit review flags, live audit and handoff. |
| Harsha Vardhan | [PR #3](https://github.com/parasmani-dev/Agent/pull/3), comparison/review/export foundation | Paras completed comparison/citation/source separation and PDF validation. |
| Paras | Foundation, reviews and codex/final-integration | Live UI/orchestration, correction/approval flow, provenance/errors, exports, config, integrated testing and final documentation. |

Credit describes actual work; completion fixes are not attributed to the original
owner when Paras performed them. The original meaningful commits remain in Git.

## Four-minute demonstration script

1. 0:00-0:30: explain the student problem, evidence-first scope and fixed tool pipeline.
2. 0:30-1:15: show a real topic search, source links and selection of 3-5 papers.
3. 1:15-2:15: analyze or show a prepared real run, inspect coverage and verify a field
   in the original PDF. Demonstrate correcting a mismatched dataset/condition.
4. 2:15-3:00: show the comparison and explain why incompatible scores cannot rank methods.
5. 3:00-4:00: inspect references/cautious questions, acknowledge evidence review,
   export the bounded PDF and audit, then identify remaining limitations.

If service quota is unavailable, switch to the labelled synthetic demo and clearly
state that it proves the offline workflow, not live source accuracy. Before final
submission the team still chooses and approves its actual corpus, checks the final
export, and records the demo video; this document does not claim those human steps
have already happened.


## Post-integration correction: Spiking-DD

A user-provided live output for [Spiking-DD](https://arxiv.org/abs/2407.20633)
revealed that full text coverage can coexist with missing extracted facts. Source
pages 5-7 contain implementation conditions and an explicit limitations section;
the earlier summary missed them and mixed training progress with Table 1 results.
This is a substantive extraction defect, not proof that the paper omitted the facts.

The corrective update adds source-reference consolidation across sections, preserves
raw accepted candidates in the audit, and rejects unsupported claims of absence.
It removes the two canvas grids from the summary diagnostics/correction form in favor
of an HTML table and native fields, and makes missing-evidence text coverage-aware.
This adds one bounded consolidation stage for multi-section analysis. The original
249-test/three-paper validation record above is historical; correction validation
is recorded in the corresponding PR update and source-audit notes.
