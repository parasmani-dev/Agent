# Submission and demonstration checklist

## Problem statement

Students spend substantial time finding, understanding and comparing research
papers. Build an assistant that converts a selected small corpus into simple
structured notes and a short review, with evidence students can inspect.
The contribution is transparent evidence and responsible comparison; this is
not a claim that research summarization itself is new.

## Required artifacts

- Problem statement and workflow diagram (README provides the starter diagram).
- Working code invoking at least three tools. Distinguish deterministic pipeline
  calls from any model-directed function calling in the final report.
- A reproducible offline demo plus a real-source end-to-end check.
- 1–2 page literature review with authentic references from selected papers.
- A 3–5 minute demo recording or live presentation.
- Design report: architecture, contracts, tool roles, model/provider, test cases,
  actual test results, limitations, human control and individual contributions.

## Suggested 4-minute demo (after live integration)

1. 0:00–0:30: explain the topic, problem and evidence-first approach.
2. 0:30–1:15: search and select 3–5 open papers; show authentic source links.
3. 1:15–2:15: inspect structured notes and verify one numerical claim in its PDF.
4. 2:15–3:00: compare papers; explain one incompatible dataset/metric warning.
5. 3:00–4:00: inspect cautious gaps, references and exported review; explain
   limitations and where a student must approve/correct the output.

Keep an offline fallback ready and explicitly label it synthetic. Do not present
the starter fixture run as evidence that real APIs or LLM analysis work.

## Test matrix

| Scenario | Expected behavior | Owner |
|---|---|---|
| Blank topic / zero selection | Clear validation; no generated review | Paras |
| API timeout, throttling, zero results | Actionable error or empty state; no fake results | Tarun |
| Duplicate paper versions | Stable deduplicated records | Tarun |
| Scanned/corrupt/encrypted PDF | Explicit ingestion error; no invented text | Tanmay |
| Oversized/non-PDF download | Bounded failure | Tanmay |
| Missing dataset/result | Not reported | Nishanth |
| Unsupported quote/foreign evidence | Reject or flag claim | Nishanth |
| Prompt instructions inside a paper | Treated as document content | Nishanth |
| Different metrics/datasets/splits | Comparability warning, no simplistic winner | Harsha |
| Unknown citation in review | Reject or flag reference | Harsha |
| Paper selection changes | Old output cleared | Paras |
| Provider unavailable | Demo remains usable; live failure is disclosed | Paras |

## Report outline

1. Problem, target users and limited project scope.
2. Existing approaches and the chosen evidence-first direction.
3. Architecture, contracts and tool invocation sequence.
4. Implementation, provider setup and data handling.
5. Tests with actual outcomes and a manual source-audit example.
6. Results: summary, comparison and literature-review screenshots.
7. Limitations: retrieval coverage, PDF extraction, factuality, costs and fair comparison.
8. Human control: paper selection, evidence audit and approval before reuse.
9. Contributions: member, issue, branch, PR and actual work completed.
10. References and instructions to reproduce the demo.
