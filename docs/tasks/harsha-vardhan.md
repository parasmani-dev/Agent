# Harsha Vardhan — comparison, review and references

Branch: `feat/review-synthesis` → PR into `main`; reviewer: Paras.
Own: `research_agent/synthesis.py`, `tests/test_synthesis.py`, export helpers
and implementation notes. Do not edit other tools, UI, models or requirements.

## Work

1. Extend comparison to show method, dataset, sample size/split, metric, results,
   conditions and limitations when supported. Make missing information visible.
2. Flag incompatible datasets, splits, metrics and conditions; do not rank 95%
   accuracy above 0.90 F1, or results from different datasets, as proof of quality.
3. Generate a coherent real-paper review from supplied summaries with citations
   tied to actual paper IDs and metadata. Preserve the offline demo renderer.
4. Check every cited ID against the selected records; reject unknown references.
   Distinguish author-stated limitations from inferred candidate research questions.
5. Include disagreements only when supplied findings support them. Use qualified
   gap language such as 'not addressed in the selected papers'.
6. Keep Markdown export and add PDF or DOCX export after the core review works.
   Target 1–2 pages and verify the rendered output, rather than relying only on
   a word count. Coordinate export dependencies with Paras.

## Done when

- Tests cover incompatible metrics/conditions, missing fields, empty selection,
  unknown citations, duplicate references and cautious gap descriptions.
- Each factual review claim has a source locator; reference entries use actual
  metadata and source links. No invented DOI, author, score or publication year.
- Printed/exported review is readable and within the agreed page limit.
- Real synthesis can use Nishanth's provider adapter once merged; develop using
  summaries and a mocked adapter before that so your work is not blocked.

## Suggested meaningful commits

1. `feat(synthesis): add cited review and responsible paper comparison`
2. `test(synthesis): validate citations and document export checks`

Hand-off: show Paras expected comparison rows, Markdown output and the export
helper signature. The team lead connects these to the Streamlit interface.
