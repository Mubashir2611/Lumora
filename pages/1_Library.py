import csv
from io import StringIO

import streamlit as st
from db.database import SessionLocal
from db.schema import Paper
from graph.paper_graph import get_related_papers

st.set_page_config(page_title="Paper Library", page_icon="📚", layout="wide")
st.title("📚 Paper Library")

db = SessionLocal()
papers = db.query(Paper).order_by(Paper.created_at.desc()).all()
db.close()

if not papers:
    st.info("No papers yet. Go to Upload to add your first paper.")
else:
    search = st.text_input("Search title, author, or abstract")
    years = sorted({paper.year for paper in papers if paper.year is not None})
    selected_years = st.multiselect("Filter by year", years)
    query = search.casefold().strip()
    visible_papers = [
        paper for paper in papers
        if (not query or query in " ".join(
            [paper.title or "", paper.authors or "", paper.abstract or ""]
        ).casefold())
        and (not selected_years or paper.year in selected_years)
    ]

    st.markdown(f"**Showing {len(visible_papers)} of {len(papers)} papers**")
    export = StringIO()
    writer = csv.writer(export)
    writer.writerow(["title", "authors", "year", "doi", "abstract", "source"])
    for paper in visible_papers:
        writer.writerow([
            paper.title, paper.authors, paper.year, paper.doi,
            paper.abstract, paper.file_path
        ])
    st.download_button(
        "Export visible papers as CSV",
        data=export.getvalue(),
        file_name="research-library.csv",
        mime="text/csv"
    )
    st.divider()

    for paper in visible_papers:
        with st.expander(f"📄 {paper.title or 'Untitled'} ({paper.year or 'n/a'})"):
            col1, col2 = st.columns([2, 1])
            with col1:
                if paper.authors:
                    st.caption(f"**Authors:** {paper.authors}")
                if paper.abstract:
                    st.write(paper.abstract[:400] + ("..." if len(paper.abstract) > 400 else ""))
                if paper.file_path and paper.file_path.startswith(("http://", "https://")):
                    st.link_button("Open source page", paper.file_path)
            with col2:
                # Related papers from Neo4j
                related = get_related_papers(str(paper.paper_id))
                if related:
                    st.caption("**Related papers:**")
                    for r in related:
                        st.caption(f"🔗 {r['title'][:45]} ({r['shared_concepts']} shared)")