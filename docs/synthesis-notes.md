# Synthesis implementation and handoff

## Behavior

`compare_papers(summaries)` retains the shared list-of-dictionaries contract. Rows
include method, dataset, explicitly labelled sample size/split, every recognized
metric, result, conditions and limitations. Numeric metric values are never used
as sample sizes. Unrecognized details remain `Not reported`.

`comparison_notes(summaries)` compares datasets, conditions and metric names,
never scores. Missing details mean compatibility is unknown. Even identical
reported fields do not establish identical evaluation protocols.

`write_review(topic, summaries)` is a deterministic renderer of supplied Summary
objects. It makes no provider calls, invents no metadata, and can consume
Nishanth's Summary output without importing his adapter. The offline synthetic
renderer remains available. Mixed synthetic/real records, mismatched source
kinds, abstract-only records and duplicate IDs are rejected. The current shared
schema cannot express abstract locators, so rejecting them prevents fake PDF page
citations. Missing fields are visibly `Not reported`.

Real reviews contain six fields per paper with evidence locators, a bounded
comparison of reported datasets/protocols, qualified research questions, supplied
references, and an explicit human verification step. Original authors, years,
titles and URLs are retained. No disagreement or wider-literature gap is inferred
from scores. Citation validation recognizes modern and legacy arXiv IDs, rejects
unknown bracketed IDs (including linked labels) and unsupported PDF pages. Bracketed
text is reserved for citations; source prose with unrelated bracketed labels must
be reviewed before export rather than silently treated as a selected reference.

## Export setup and signatures

```powershell
python -m pip install -r requirements.txt -r requirements-export.txt
```

- `export_markdown(review, output_path) -> Path` saves the full Markdown.
- `export_pdf(review, output_path, *, max_pages=2) -> Path` renders A4 at readable
  9-point body size with page numbers, headings, emphasis and wrapped table cells.
  Source HTML is escaped rather than executed as formatting. The PDF is built in
  memory and checked with pypdf before replacing the output file. Oversized output
  raises an actionable error; text is never cut to fit. Shorten the input notes or
  explicitly opt into a different page limit for a longer working draft.

ReportLab is optional for normal demo/Markdown use. CI installs the optional
requirements so PDF tests cannot be skipped in GitHub Actions. This dependency
and CI change is included by Paras as part of completing the PR, without changing
shared models, UI or the other tools.

## Validation - December 3, 2026

- Full suite: `python -m pytest -q` - 52 passed on Python 3.14/Windows.
- Regression cases include precision/sample-size confusion, explicit sample
  counts, metrics before/after values, incompatible/missing conditions, modern
  and legacy citations, unknown/linked references and invalid pages, mixed demo
  sources, abstract-only evidence, missing fields, cautious gap wording, PDF
  evidence retention, table escaping and overflow preserving existing output.
- Rendered the five-paper full-text boundary fixture and all three synthetic
  demo papers with ReportLab 4.5.1. Used pypdf for page counts and pdftoppm for
  rendering, then visually inspected every page. Both were within two pages;
  titles, evidence, references and footers were readable with no clipped text.
- These are explicitly test fixtures, not a manual factuality audit of real
  papers. Final real-corpus auditing still requires Nishanth's verified summaries
  and the team's end-to-end source audit. Synthesis cannot prove that an input
  quote semantically supports a supplied claim.

## Integration

The lead should use the comparison rows in the UI, show warnings, and expose
Markdown/PDF export only after the user reviews the evidence. Keep extraction
coverage/rejection warnings from Nishanth's separate report visible alongside the
review. Re-run the page-limit check for the actual selected corpus: arbitrary
length summaries cannot be guaranteed to fit into two pages without editing.
