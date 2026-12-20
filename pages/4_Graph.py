import streamlit as st
import streamlit.components.v1 as components
from db.database import SessionLocal
from db.schema import Paper
# from graph.graph_visualiser import build_graph_for_paper
from graph.graph_visualiser import build_graph_for_all_papers

st.set_page_config(page_title="Graph View", page_icon="🕸️", layout="wide")
st.title("🕸️ Knowledge graph")
st.write("See how your papers connect through shared concepts and authors.")

db = SessionLocal()
papers = db.query(Paper).all()
db.close()

if not papers:
    st.info("No papers uploaded yet.")
else:
    paper_map = {(p.title or "Untitled")[:60]: str(p.paper_id) for p in papers}
    selected = st.selectbox("Select paper to visualise", list(paper_map.keys()))
    paper_id = paper_map[selected]

    st.caption("🔴 Paper    🟢 Concept    🔵 Author    🟡 Related paper")

    with st.spinner("Loading graph from Neo4j..."):
        graph_html = build_graph_for_all_papers()

    if graph_html:
       components.html(graph_html, height=650, scrolling=False)
    else:
        st.info("No papers in Neo4j yet. Upload papers first.")