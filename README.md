# Research Paper Summariser Agent

A student team project led by Paras. The goal is to help students understand a
small collection of papers and check the evidence behind a literature review.
The project concept is in `research_paper_summariser.pdf`.

Repository: https://github.com/parasmani-dev/Agent

## Complete workflow

- **Offline demo:** three explicitly fictional papers; no API key or network.
- **Live research:** query the official arXiv API, select up to five real papers,
  download their PDFs or upload matching local PDFs, then extract six structured
  fields with checkable physical-page evidence using Groq. Multiple sections are
  consolidated using references to original source blocks, with one extra bounded stage.
- **Evidence review:** inspect quotes, PDF-reading warnings, coverage, rejected
  claims and experiment-alignment flags. Correct notes and supporting page numbers.
- **Comparison:** inspect datasets, splits, metrics, conditions and missing facts
  without treating incompatible scores as a leaderboard.
- **Review and export:** check references and approve the live evidence before
  downloading Markdown, a JSON evidence audit, or a PDF with a two-page default.
  Oversized or unrenderable PDFs fail clearly; no text is silently cut or lost.
- Per-paper errors are displayed and excluded papers are disclosed in the review.
  Changing mode, topic, selection, uploads or analysis budget clears old output.

The model does **not** autonomously choose tools. This app orchestrates a fixed,
sequential pipeline. Quote validation does **not** prove that a claim is true or
that its metric, dataset and split belong to the same experiment. Human review is
part of the workflow, not an optional claim of automatic factuality.

## Run locally on Windows

Use Python **3.11 or newer**. Validated locally with Python 3.14 and Streamlit 1.68.

```powershell
git clone https://github.com/parasmani-dev/Agent.git
cd Agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open the localhost URL printed by Streamlit. The app starts in **Offline demo**.
Select papers and choose **Run demonstration** to check all stages without a key.
PDF export dependencies are included in a normal installation.

For live AI analysis, create `.env` next to `app.py` if it does not already exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit that local file with your own `GROQ_API_KEY` and a currently available
`GROQ_MODEL`. Set optional `GROQ_REASONING_EFFORT` only when the model supports it.
Never commit the real file or paste credentials into a chat. Search and PDF
reading do not require an API key; live extraction does.

Configuration precedence is process environment, top-level
`.streamlit/secrets.toml`, then `.env`. The app reads configuration server-side;
it does not expose the key in a browser form or put it in downloaded results.
The live workflow sends selected PDF text to Groq and uses that account's quota.

In **Live research**:

1. Enter a topic, search arXiv, and select 1-5 records (3-5 recommended).
2. Optionally upload a matching PDF for any selected record. Otherwise the app
   downloads the open arXiv PDF. Uploads are limited to 50 MiB, ingestion to 200 pages.
3. Choose **Analyze selected papers**. Check partial failures and text coverage.
4. Inspect each field and its supporting passages. Under **Correct these notes**,
   edit values and comma-separated physical PDF page numbers, then apply changes.
5. Compare carefully, check references, acknowledge the evidence checks, and export.
   Corrections reset approval and invalidate any previously prepared PDF.

Local PDFs are temporary and cleaned after a run; extracted pages and reports
remain in that browser session. Download your review/audit before closing it.

## Tests and verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Normal tests use authored fixtures and mocked HTTP/providers, with no live key or
network. See [final integration record](docs/FINAL_REPORT.md) for actual counts,
source URLs, coverage, failure checks and the browser/PDF inspection record.

## Architecture

```mermaid
flowchart TD
    A[Topic and source mode] --> B[arXiv discovery or offline fixtures]
    B --> C[Student selects papers]
    C --> D[Controlled download or matching PDF upload]
    D --> E[Bounded reader and physical-page passages]
    E --> F[Groq structured extraction and validation report]
    F --> G[Evidence inspection and human corrections]
    G --> H[Responsible comparison and cited review]
    H --> I[Human acknowledgement]
    I --> J[Markdown, evidence audit, bounded PDF]
    D -. failed paper .-> K[Disclose exclusion; never substitute demo data]
    F -. failed paper .-> K
```

Module entry points remain in [the shared contracts](docs/CONTRACTS.md).
`run_demo` preserves the deterministic path; `run_live` retains extraction and
reader reports, handles each selected paper independently, and synthesizes only
successful summaries. `apply_corrections` regenerates the review while retaining
original AI audit information. The UI never marks semantic support as verified.

## Team ownership

| Member | Branch | Primary files | Assignment |
|---|---|---|---|
| Paras (lead) | `feat/foundation`, then `feat/integration` | `app.py`, `models.py`, `pipeline.py`, shared configuration, CI | Foundation, integration, approvals and release |
| Tarun | `feat/paper-discovery` | `research_agent/discovery.py`, `tests/test_discovery.py` | [Discovery](docs/tasks/tarun.md) |
| Tanmay | `feat/pdf-reader` | `research_agent/reader.py`, `tests/test_reader.py` | [Reader](docs/tasks/tanmay.md) |
| Nishanth | `feat/evidence-extraction` | `research_agent/extraction.py`, `tests/test_extraction.py` | [Extraction](docs/tasks/nishanth.md) |
| Harsha Vardhan | `feat/review-synthesis` | `research_agent/synthesis.py`, `tests/test_synthesis.py` | [Synthesis](docs/tasks/harsha-vardhan.md) |

See [team plan](docs/TEAM_PLAN.md), [contracts](docs/CONTRACTS.md),
[contribution rules](CONTRIBUTING.md), and [demo/report checklist](docs/DELIVERABLES.md).

## Limits and remaining submission work

- arXiv is the only discovery source and does not cover every discipline.
- OCR, chart understanding, and reliable table/column reconstruction are not provided.
- Long papers may be partially sent to the model. Missing fields mean not found in
  retained evidence, not proof of absence. Model quotes can fail conservative matching.
- Numeric matching does not establish semantic support. Facts from different
  experiments can be combined incorrectly; inspect and correct them.
- Abstract-only evidence is refused until the shared schema supports non-PDF locators.
- Provider limits, availability and costs depend on the configured account. Retries
  are bounded and quota exhaustion is shown rather than hidden.
- PDF export targets 1-2 pages at readable size. Shorten field notes if the limit
  is exceeded. Embedded fonts preserve supported text; unsupported glyphs cause a
  clear error, with Markdown available to preserve the original characters.
- Candidate questions apply only to the selected corpus. No claim of research
  novelty, exhaustive coverage or automatic factual accuracy is made.

The integrated code, design/test record and demo script are provided here.
Before academic submission, the team must approve its **actual final corpus**,
check the downloaded review and record the 3-5 minute demo. See
[submission checklist](docs/DELIVERABLES.md) and [final report](docs/FINAL_REPORT.md).
