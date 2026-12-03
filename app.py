"""Run with: python -m streamlit run app.py"""
import streamlit as st

from research_agent.discovery import search_papers
from research_agent.pipeline import run_demo

st.set_page_config(page_title="Research Paper Summariser", page_icon="📚", layout="wide")
st.title("Research Paper Summariser")
st.caption("Team foundation • evidence-first summaries and careful comparisons")
st.warning("Demo mode: all three papers, authors, page passages and results are synthetic. "
           "Live search and AI summarization are team milestones, not enabled features.")
topic = st.text_input("Research topic", value="Camera-based road accident detection")
st.caption("The demo always uses the same three road-accident fixtures, for any topic.")
papers = search_papers(topic) if topic.strip() else []
chosen = st.multiselect("Select demonstration papers", [p.id for p in papers],
                        default=[p.id for p in papers],
                        format_func=lambda pid: next(p.title for p in papers if p.id == pid))
if "result" in st.session_state and st.session_state.get("inputs") != (topic, tuple(chosen)):
    del st.session_state["result"]
if st.button("Run demonstration", type="primary", disabled=not chosen or not topic.strip()):
    with st.spinner("Reading fixtures and preparing the review..."):
        st.session_state["result"] = run_demo(topic, [p for p in papers if p.id in chosen])
        st.session_state["inputs"] = (topic, tuple(chosen))
result = st.session_state.get("result")
if result:
    summary_tab, compare_tab, review_tab = st.tabs(["Summaries & evidence", "Comparison", "Review"])
    with summary_tab:
        for summary in result.summaries:
            st.subheader(summary.paper.title)
            st.caption(f"{summary.paper.id} • source: {summary.source_kind}")
            for claim in summary.claims:
                st.markdown(f"**{claim.field.title()}:** {claim.value}")
                with st.expander(f"Evidence for {claim.field}"):
                    for passage in claim.evidence:
                        st.caption(f"{passage.paper_id}, synthetic page {passage.page}")
                        st.text(passage.text)
                    if not claim.evidence:
                        st.write("Not reported in the supplied text.")
    with compare_tab:
        st.dataframe(result.comparison, hide_index=True, width="stretch")
        for note in result.notes:
            st.info(note)
    with review_tab:
        st.markdown(result.review)
        st.download_button("Download demo review (.md)", result.review,
                           file_name="demo_literature_review.md", mime="text/markdown")
