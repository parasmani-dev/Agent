"""Run with: python -m streamlit run app.py"""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from research_agent.config import provider_settings
from research_agent.discovery import DiscoveryError, search_papers
from research_agent.llm import GroqClient, LLMError
from research_agent.pipeline import PipelineError, apply_corrections, run_demo, run_live
from research_agent.reader import MAX_FILE_SIZE
from research_agent.synthesis import export_pdf

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Research Paper Summariser", page_icon="📚", layout="wide")


def clear_output():
    for key in ("result", "inputs", "pdf_bytes", "run_error", "paper_errors"):
        st.session_state.pop(key, None)
    st.session_state["revision"] = st.session_state.get("revision", 0) + 1


def failures_view(failures):
    for failure in failures:
        st.error(f"{failure.paper.title} — {failure.stage}: {failure.message}")


with st.sidebar:
    st.header("Research workspace")
    mode = st.radio("Source mode", ["Offline demo", "Live research"], key="mode")
    st.markdown("**1. Find & select**\n\n**2. Read & analyze**\n\n**3. Check evidence**\n\n**4. Export review**")
    st.divider()
    st.caption("You choose the papers and approve the evidence. Scores from different tests are not a leaderboard.")
    st.caption("This app runs a fixed tool pipeline. The model extracts facts; it does not autonomously choose tools.")

live = mode == "Live research"
st.title("Research Paper Summariser")
st.caption("Find the papers. Understand the evidence. Write a review you can check.")
if live:
    st.info("Live research uses authentic arXiv metadata and full PDFs. AI notes remain unverified until you check their supporting pages.")
else:
    st.warning("SYNTHETIC DEMO: all three papers, authors, passages and results are fictional. The fixed road-accident corpus is used for every topic.")

topic = st.text_input("Research topic", value="Camera-based road accident detection", key="topic")
context = (mode, topic.strip())
if st.session_state.get("context") != context:
    clear_output()
    st.session_state.pop("search_results", None)
    st.session_state.pop("search_error", None)
    st.session_state["context"] = context

settings = {}
config_error = None
if live:
    try:
        settings = provider_settings(ROOT)
    except (ValueError, OSError) as error:
        config_error = str(error)
    configured = bool(settings.get("GROQ_API_KEY") and settings.get("GROQ_MODEL"))
    with st.sidebar:
        if configured:
            st.success("Live AI configuration found")
        else:
            st.warning("Live AI needs configuration")
        with st.expander("Local setup"):
            st.code("GROQ_API_KEY=your_key\nGROQ_MODEL=your_model\n# Optional for compatible reasoning models:\nGROQ_REASONING_EFFORT=low", language="text")
            st.caption("Save these settings in .env next to app.py, use process variables, or top-level .streamlit/secrets.toml settings. Keys stay on the server.")
        max_chunks = st.slider("Text sections per paper", 1, 12, 8,
                               help="A larger budget reads more text and uses more of your model quota. Multi-section notes use an additional bounded consolidation stage. Long PDFs can still be partly read.")
    if config_error:
        st.error(config_error)
    search_limit = st.number_input("Maximum search results", min_value=3, max_value=10, value=5)
    if st.button("Search arXiv", key="search", disabled=not topic.strip()):
        clear_output()
        st.session_state["search_generation"] = st.session_state.get("search_generation", 0) + 1
        st.session_state.pop("search_results", None)
        st.session_state.pop("search_error", None)
        try:
            with st.spinner("Searching arXiv..."):
                st.session_state["search_results"] = search_papers(topic, int(search_limit), demo=False)
        except (DiscoveryError, ValueError) as error:
            st.session_state["search_error"] = str(error)
    if st.session_state.get("search_error"):
        st.error(st.session_state["search_error"])
    papers = st.session_state.get("search_results", [])
    if "search_results" in st.session_state and not papers:
        st.info("No papers found. Try fewer or broader search terms.")
else:
    papers = search_papers(topic) if topic.strip() else []
    configured = True
    max_chunks = 8

paper_map = {paper.id: paper for paper in papers}
# A new search starts a fresh selection even if some identifiers overlap.
selection_key = "selection_" + hashlib.sha256(repr((context, tuple(paper_map), st.session_state.get("search_generation", 0))).encode()).hexdigest()[:16]
chosen = st.multiselect("Select papers" if live else "Select demonstration papers", list(paper_map),
                        default=[] if live else list(paper_map), max_selections=5,
                        format_func=lambda pid: paper_map[pid].title, key=selection_key)
selected = [paper_map[pid] for pid in chosen]
uploads = {}
invalid_upload = False
if live and selected:
    st.caption("Choose 3-5 papers for a useful comparison. One paper is also supported for evidence checking.")
    with st.expander("Selected papers & optional PDF uploads", expanded=True):
        for paper in selected:
            st.markdown(f"**{paper.title}**")
            st.caption(f"{', '.join(paper.authors)} · {paper.year} · {paper.id}")
            st.link_button("View arXiv source", paper.source_url)
            uploaded = st.file_uploader(f"Optional full PDF for {paper.id}", type=["pdf"],
                                        key=f"upload_{paper.id}", max_upload_size=50,
                                        help="If omitted, the app downloads the open arXiv PDF. An upload must match this selected paper.")
            if uploaded is not None:
                if uploaded.size > MAX_FILE_SIZE:
                    st.error("This PDF exceeds the 50 MiB reader limit.")
                    invalid_upload = True
                else:
                    uploads[paper.id] = uploaded.getvalue()
    st.caption("Live analysis sends selected PDF text to Groq and uses your account quota.")
    st.caption("Uploaded PDFs must match the selected metadata. Physical PDF page numbers are used, which may differ from printed page labels.")

fingerprint = ("section-consolidation-v2", context, tuple(chosen), max_chunks, settings.get("GROQ_MODEL"),
               settings.get("GROQ_REASONING_EFFORT"),
               tuple((pid, hashlib.sha256(data).hexdigest()) for pid, data in uploads.items()))
if st.session_state.get("observed_inputs") != fingerprint:
    clear_output()
    st.session_state["observed_inputs"] = fingerprint

if live and not configured:
    st.info("You can search without a key. Configure Groq locally to analyze the selected full PDFs.")
label = "Analyze selected papers" if live else "Run demonstration"
if st.button(label, key="run", type="primary",
             disabled=not chosen or not topic.strip() or not configured or invalid_upload):
    clear_output()
    try:
        if live:
            progress = st.progress(0, text="Starting selected papers...")
            client = GroqClient.from_env(settings)
            result = run_live(topic, selected, uploads=uploads, client=client, max_chunks=max_chunks,
                              progress=lambda done, total, text: progress.progress(done / total, text=text))
        else:
            with st.spinner("Reading fixtures and preparing the review..."):
                result = run_demo(topic, selected)
        st.session_state["result"] = result
        st.session_state["inputs"] = fingerprint
    except PipelineError as error:
        st.session_state["run_error"] = str(error)
        st.session_state["paper_errors"] = error.failures
    except (LLMError, ValueError, OSError) as error:
        st.session_state["run_error"] = str(error)

if st.session_state.get("run_error"):
    st.error(st.session_state["run_error"])
    failures_view(st.session_state.get("paper_errors", []))
result = st.session_state.get("result")
if result:
    revision = st.session_state.get("revision", 0)
    count, facts, missing = st.columns(3)
    count.metric("Papers analyzed", f"{len(result.summaries)} / {result.selected_count}")
    facts.metric("Fields with evidence", sum(c.value != "Not reported" for s in result.summaries for c in s.claims))
    missing.metric("Fields not reported", sum(c.value == "Not reported" for s in result.summaries for c in s.claims))
    if result.failures:
        st.warning("Some selected papers failed. They are excluded and disclosed in the exported review.")
        failures_view(result.failures)
    if result.mode == "live":
        st.warning("Quote matching confirms source words, not their meaning. Check dataset, metric, split and experiment alignment before approving this review.")
    summary_tab, compare_tab, review_tab = st.tabs(["Summaries & evidence", "Comparison", "Review & export"])
    with summary_tab:
        for summary in result.summaries:
            st.subheader(summary.paper.title)
            st.caption(f"{summary.paper.id} · {'synthetic demonstration' if summary.paper.is_demo else 'full-text PDF'}")
            if summary.paper.source_url:
                st.link_button("Open original paper", summary.paper.source_url, key=f"source_{summary.paper.id}")
            report = result.reports.get(summary.paper.id)
            if report:
                coverage = report.coverage
                percent = 100 * coverage.chars_sent / max(1, coverage.chars_total)
                coverage_label = "100%" if not coverage.truncated else f"{min(percent, 99.9):.1f}%"
                st.caption(f"Text supplied to model: {coverage_label} · {len(coverage.pages_sent)} of {coverage.total_pages} text-bearing pages seen · {report.model_calls} model calls / {report.provider_requests} HTTP requests")
                with st.expander("Coverage & review warnings", expanded=False):
                    if report.reconciled:
                        st.caption("Source sections were consolidated into one summary; earlier candidates remain in the audit download.")
                    for flag in report.review_flags:
                        if not flag.startswith("semantic support is unverified"):
                            st.warning(flag)
                    for warning in result.reader_warnings.get(summary.paper.id, []):
                        st.warning(warning)
                    if report.rejected:
                        st.table([asdict(item) for item in report.rejected])
            if summary.paper.id in result.edited_papers:
                st.info("These notes include human corrections. The extraction report describes the original AI output.")
            for claim in summary.claims:
                st.markdown(f"**{claim.field.title()}:** {claim.value}")
                with st.expander(f"Evidence for {claim.field}"):
                    for passage in claim.evidence:
                        st.caption(f"{passage.paper_id}, {'synthetic page' if summary.paper.is_demo else 'physical PDF page'} {passage.page}")
                        st.text(passage.text)
                    if not claim.evidence:
                        if report and not report.coverage.truncated:
                            st.write("No supporting evidence was retained for this field. Supplying all text does not guarantee every fact was extracted.")
                        else:
                            st.write("Not reported in the retained evidence. Unread text may contain this information.")
            if result.mode == "live":
                with st.expander("Correct these notes"):
                    st.caption("Edit a value and enter the supporting physical PDF pages, separated by commas. Use Not reported for unsupported information. Changed claims retain the full text from those pages for checking.")
                    with st.form(f"edit_{summary.paper.id}_{revision}"):
                        rows = []
                        for claim in summary.claims:
                            value = st.text_area(claim.field.title(), value=claim.value,
                                                 key=f"value_{summary.paper.id}_{claim.field}_{revision}")
                            pages = st.text_input(f"Evidence pages for {claim.field}",
                                                  value=", ".join(map(str, sorted({p.page for p in claim.evidence}))),
                                                  key=f"pages_{summary.paper.id}_{claim.field}_{revision}")
                            rows.append({"Field": claim.field, "Value": value, "Evidence pages": pages})
                        save = st.form_submit_button("Apply corrections")
                    if save:
                        try:
                            updated = apply_corrections(topic, result, summary.paper.id, rows)
                            clear_output()
                            st.session_state["result"] = updated
                            st.session_state["inputs"] = fingerprint
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
    with compare_tab:
        st.dataframe(result.comparison, hide_index=True, width="stretch")
        for note in result.notes:
            st.info(note)
        st.caption("Not reported means absent from the retained evidence, not necessarily absent from the paper.")
    with review_tab:
        st.markdown(result.review)
        approved = result.mode == "demo" or st.checkbox(
            "I checked the supporting pages, references, coverage and dataset/result alignment, including any excluded papers.",
            key=f"approved_{revision}")
        if result.mode == "live" and not approved:
            st.info("Review or correct the evidence in the first tab, then acknowledge the checks to enable export.")
        prefix = "demo_" if result.mode == "demo" else ""
        st.download_button("Download review (.md)", result.review, file_name=prefix + "literature_review.md",
                           mime="text/markdown", disabled=not approved)
        audit = {
            "mode": result.mode, "human_review_acknowledged": bool(approved) if result.mode == "live" else False,
            "edited_papers": result.edited_papers,
            "summaries": [asdict(s) for s in result.summaries],
            "extraction_reports": {pid: asdict(report) for pid, report in result.reports.items()},
            "reader_warnings": result.reader_warnings, "pdf_sources": result.sources,
            "excluded_papers": [asdict(f) for f in result.failures],
        }
        st.download_button("Download evidence audit (.json)", json.dumps(audit, ensure_ascii=False, indent=2),
                           file_name=prefix + "evidence_audit.json", mime="application/json", disabled=not approved)
        if st.button("Prepare PDF (1-2 pages)", key=f"prepare_pdf_{revision}", disabled=not approved):
            try:
                with TemporaryDirectory(prefix="research-review-") as directory:
                    path = export_pdf(result.review, Path(directory) / "review.pdf")
                    st.session_state["pdf_bytes"] = path.read_bytes()
            except (RuntimeError, ValueError) as error:
                st.warning(str(error))
                st.caption("Shorten the field notes with their evidence intact and try again. Markdown keeps the complete draft.")
        if st.session_state.get("pdf_bytes"):
            st.download_button("Download review (.pdf)", st.session_state["pdf_bytes"],
                               file_name=prefix + "literature_review.pdf", mime="application/pdf", disabled=not approved)
