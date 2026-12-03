# Five-person delivery plan

## Scope and working agreement

Paras owns integration and reviews every teammate's PR. Four members develop
four isolated tools against shared dataclasses. Start from the same foundation
commit so work can proceed concurrently. Plan for about 8–10 working days,
adjusted to the submission deadline. No feature is complete merely because its
demo works with fictional records.

## Ownership

| Person | Accountable outcome | First PR: implementation | Second substantive commit in that PR |
|---|---|---|---|
| Paras | Runnable foundation and integration | Shared contracts, demo pipeline and Streamlit UI | Integration tests, setup and team documentation |
| Tarun | Topic → real deduplicated paper metadata | arXiv API adapter; retain explicit demo mode | Mocked search/error tests and API notes |
| Tanmay | Selected paper → page-aware document | Local PDF handling and controlled download | PDF/error tests and extraction limitations |
| Nishanth | Document → grounded structured summary | Provider adapter and structured extraction | Evidence validation tests and prompt notes |
| Harsha Vardhan | Summaries → responsible comparison and review | Comparison, citations and synthesis | Citation/comparison tests and export notes |

The commit descriptions are suggested units of genuine work, not text to copy
regardless of what changed. A member can submit multiple smaller PRs, but each PR
must independently contain at least two meaningful commits.

## Milestones and merge order

1. **Foundation, day 1 — Paras:** publish this starter, run the demo together,
   explain contracts, create the four issues, add collaborators and main rules.
2. **Tool development, days 2–4 — all four members:** work in parallel. Use
   fixtures at module boundaries. Each opens a draft PR early and reports
   completed work, next step and blocker in the team channel.
3. **Review, days 4–6 — Paras:** review small PRs. Suggested merge order:
   discovery, reader, extraction, synthesis. A later module can be reviewed
   earlier using test fixtures, so nobody needs to wait to start.
4. **Integration, days 6–8 — Paras:** add live/demo mode, provider configuration,
   select-and-download flow, progress/error handling, and live pipeline routing.
   Keep keys on the server. Confirm at least three tools are actually invoked.
   If the rubric requires model-chosen calls, add explicit tool schemas and
   record those calls; never describe a fixed pipeline as autonomous reasoning.
5. **Evidence audit, days 8–9 — all:** manually check 3–5 openly available papers,
   locators, metadata, metrics and unsupported claims. Harsha checks the printed
   review is 1–2 pages, references included or separately labelled as required.
6. **Submission, day 10 — Paras:** merge approved fixes, tag a tested version,
   record the demo and collect individual contributions in the report.

## Dependencies and conflict prevention

- Tarun returns `Paper`; Tanmay consumes it and returns `Document`.
- Nishanth consumes `Document` and returns `Summary` with source passages.
- Harsha consumes summaries; he must not re-fetch or invent paper metadata.
- All four use `tests/test_pipeline.py` as a regression boundary; Paras owns it.
- Shared schema changes go through Paras and must be communicated to everyone.
- Dependency requests are described in PRs; Paras updates shared requirements
  and verifies compatibility instead of four members editing them independently.
- Do not copy another member's feature into your branch while waiting for merge.

## Final acceptance gate

- A real topic returns selectable, relevant papers with authentic source links.
- At least three tools run end to end; no keys are required for the demo path.
- 3–5 selected papers are read; unreadable/unavailable papers are disclosed.
- Each reported extracted field carries checkable evidence or says Not reported.
- Full-text, abstract-only, and synthetic outputs are visibly distinguished.
- Comparison includes metric, dataset, split and conditions without unfair ranks.
- Review has verified references, cautious candidate gaps, and a human review step.
- Tests, demo video, flow diagram and design/limitations report are delivered.

## Repository handoff

Repository: https://github.com/parasmani-dev/Agent

The foundation is the initial baseline on `main`. The two-commit requirement
applies to subsequent feature PRs; do not manufacture a development history for
the baseline. Each teammate clones the repository and creates their assigned
branch using CONTRIBUTING.md. Do not run `git init` again inside the clone.

Paras adds all four GitHub accounts as collaborators before asking them to push
branches. Send each member their task document and the contribution rules.
Paste the task documents into GitHub issues if using issues to track progress,
assign the correct accounts, and include issue numbers in PRs.

Configure main-branch protections following CONTRIBUTING.md. CODEOWNERS and
the two-commit CI check are included, but repository protections are account
settings and are not enabled simply by uploading these files.
