# Research Paper Summariser Agent

A student team project led by Paras. The goal is to help students understand a
small collection of papers and check the evidence behind a literature review.
The project concept is in `research_paper_summariser.pdf`.

Repository: https://github.com/parasmani-dev/Agent

## What works today

- Streamlit interface with paper selection, structured summaries, supporting
  passages with synthetic page numbers, comparison notes and Markdown download.
- Offline deterministic pipeline across three **fictional** fixture papers.
- Basic page-aware extraction for local text PDFs (`reader.read_pdf`), currently
  a library function rather than an upload screen.
- Shared contracts and tests for evidence ownership, missing information,
  selection, references and unfair score comparisons.

This is a runnable teaching foundation, **not a finished AI research agent**.
It needs no API key. Demo output is fixed regardless of the entered topic.
Live API discovery, PDF downloads, LLM extraction, semantic evidence validation,
real literature synthesis and PDF/DOCX report export are not implemented.
The current Markdown output does not enforce a 1–2 page length.

## Run on Windows

Use Python 3.11 or 3.12 for the team environment.

```powershell
git clone https://github.com/parasmani-dev/Agent.git
cd Agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the localhost URL printed by Streamlit. Select papers and press **Run
demonstration**. Check evidence, comparison warnings and the downloaded review.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Architecture

```mermaid
flowchart TD
    A[Student enters topic] --> B[Search papers: Tarun]
    B --> C[Student selects papers]
    C --> D[Read PDFs and preserve pages: Tanmay]
    D --> E[Extract claims with supporting passages: Nishanth]
    E --> F[Compare methods and conditions: Harsha Vardhan]
    F --> G[Draft review and references: Harsha Vardhan]
    G --> H[Student verifies evidence and exports]
    L[Paras: shared contracts, UI, orchestration and PR review] -.-> C
    L -.-> H
```

The starter calls Python tools directly: `search_papers`, `read_demo`/`read_pdf`,
`summarize_paper`, `compare_papers`, and `write_review`. These are deterministic
pipeline stages today. Model-directed tool calling is a later integration task;
the presence of function names alone does not make the starter an LLM agent.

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

## References for implementation study

- https://github.com/xmashaxxx/research_assistant — staged discovery and synthesis.
- https://github.com/sirivarma-dev/research-assistant — Streamlit/Groq patterns.
- https://github.com/Zeraphim/ScholarSprint — paper discovery and summary UI.

These repositories are study references, not dependencies. This starter was
written for this project and does not vendor their source. Check the applicable
license and preserve attribution before reusing external code.

## Human control and limitations

Students choose the papers and verify evidence before using the report. A page
locator is not proof that a claim is supported. PDF tables, charts, scanned pages
and extraction ordering can be unreliable. Demo validation checks structure and
paper ownership; semantic factuality validation remains a team deliverable.
Reported scores must not become a leaderboard across different datasets, splits,
metrics or conditions. Candidate gaps apply to the selected corpus, not all
published research. An abstract-only fallback must never look like full-text
evidence. API keys stay local and public papers must not contain personal data.
