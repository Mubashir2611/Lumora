import streamlit as st

from db.database import SessionLocal
from db.schema import Paper
from qa.citations import citation_warning_message
from qa.qa_chain import compare_papers


st.set_page_config(page_title="Compare Papers", page_icon="⚖️", layout="wide")
st.title("⚖️ Compare papers and review literature")
st.write("Compare papers or draft a literature review grounded in retrieved passages from your library.")

db = SessionLocal()
papers = db.query(Paper).order_by(Paper.year.desc(), Paper.title.asc()).all()
db.close()

paper_labels = {
    str(paper.paper_id): f"{paper.title or 'Untitled'} ({paper.year or 'year n/a'})"
    for paper in papers
}
selected_ids = st.multiselect(
    "Choose 2–4 papers",
    options=list(paper_labels),
    format_func=lambda paper_id: paper_labels[paper_id],
    max_selections=4
)
mode = st.radio(
    "Research workflow",
    options=["comparison", "literature_review"],
    format_func=lambda value: (
        "Compare papers" if value == "comparison" else "Literature review"
    ),
    horizontal=True
)
is_literature_review = mode == "literature_review"
report_title = "Literature review" if is_literature_review else "Paper comparison"
comparison_question = st.text_area(
    "Research question or review focus",
    value=(
        "Synthesize shared themes, methods, findings, disagreements, limitations, and research gaps."
        if is_literature_review
        else "Compare the methods, datasets, main findings, and limitations."
    ),
    key=f"{mode}_question"
)
if is_literature_review:
    st.caption("The review synthesizes retrieved excerpts; it is not an exhaustive review of each full paper.")

if st.button(
    "Generate literature review" if is_literature_review else "Compare papers",
    type="primary",
    disabled=len(selected_ids) < 2
):
    with st.spinner(
        "Retrieving evidence and preparing the literature review..."
        if is_literature_review
        else "Retrieving evidence and preparing the comparison..."
    ):
        try:
            result = compare_papers(comparison_question, selected_ids, mode=mode)
        except (ValueError, RuntimeError) as exc:
            st.error(str(exc))
        else:
            warning = citation_warning_message(result["answer"], len(result["sources"]))
            if warning:
                st.warning(warning)
            st.markdown(result["answer"])
            if result["sources"]:
                st.subheader("Evidence")
                for source in result["sources"]:
                    with st.expander(
                        f"{source['citation']} {source['title']} — "
                        f"{source['section']}, page {source['page']}"
                    ):
                        st.write(source["excerpt"])
                        if source["source_url"]:
                            st.link_button("Open source page", source["source_url"])
                report = (
                    f"# {report_title}\n\n"
                    f"## Request\n{comparison_question}\n\n"
                    f"## {report_title}\n{result['answer']}\n\n"
                    "## Evidence excerpts\n"
                    + "\n\n".join(
                        f"### {s['citation']} {s['title']} — {s['section']}, page {s['page']}\n{s['excerpt']}"
                        for s in result["sources"]
                    )
                )
                st.download_button(
                    f"Download {report_title.lower()} as Markdown",
                    data=report,
                    file_name="literature-review.md" if is_literature_review else "paper-comparison.md",
                    mime="text/markdown"
                )
