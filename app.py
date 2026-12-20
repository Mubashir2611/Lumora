import uuid

import streamlit as st
from qa.qa_chain import ask
from memory.memory_manager import memory_manager
from db.database import SessionLocal
from db.schema import Paper
from graph.neo4j_client import verify_connection, create_indexes
from db.database import AUTO_CREATE_SCHEMA, engine
from db import schema
import streamlit.components.v1 as components
# from graph.graph_visualiser import build_graph_for_paper
# from graph.graph_visualiser import build_graph_for_answer
from graph.graph_visualiser import build_graph_for_question, build_graph_for_all_papers

# Page config — must be first Streamlit call
st.set_page_config(
    page_title="Research Assistant",
    page_icon="🧠",
    layout="wide"
)

# Initialise DB tables and Neo4j on first run
@st.cache_resource
def init_app():
    if AUTO_CREATE_SCHEMA:
        schema.Base.metadata.create_all(bind=engine)
    if verify_connection():
        create_indexes()
    return True
init_app()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = str(uuid.uuid4())

# --- Sidebar: paper selector ---
with st.sidebar:
    st.title("🧠 Research Assistant")
    st.divider()

    # Load papers from PostgreSQL
    db = SessionLocal()
    papers = db.query(Paper).order_by(Paper.created_at.desc()).all()
    db.close()

    paper_options = {}
    for p in papers:
        paper_options[str(p.paper_id)] = f"{(p.title or 'Untitled')[:40]} ({p.year or 'n/a'})"

    selected_paper_id = st.selectbox(
        "Search in:",
        options=[None] + list(paper_options),
        format_func=lambda paper_id: "All papers" if paper_id is None else paper_options[paper_id],
        index=0
    )

    if selected_paper_id is None:
      st.caption("🔍 Searching across all papers")
    else:
        st.caption(f"🔍 Searching in: {paper_options[selected_paper_id]}")

    if st.button("🗑 Clear conversation", use_container_width=True):
        memory_manager.new_session(st.session_state.conversation_id)
        st.session_state.messages = []
        st.session_state.conversation_id = str(uuid.uuid4())
        st.rerun()

    if st.session_state.get("messages"):
        conversation = "\n\n".join(
            f"## {msg['role'].title()}\n{msg['content']}"
            for msg in st.session_state.messages
        )
        st.download_button(
            "⬇ Export conversation",
            data=conversation,
            file_name="research-conversation.md",
            mime="text/markdown",
            use_container_width=True
        )

# --- Main: chat interface ---
st.title("💬 Ask your papers")

# Display existing messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input at bottom of page
if prompt := st.chat_input("Ask a question about your papers..."):

    # Show user message immediately
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate answer
    with st.chat_message("assistant"):
      with st.spinner("Searching papers..."):
          result = ask(
              question=prompt,
              paper_id=selected_paper_id,
              session_id=st.session_state.conversation_id
          )
  
      st.markdown(result["answer"])
      if result["sources"] and (
          not result["cited_source_numbers"] or result["invalid_citation_numbers"]
      ):
          st.warning("Citation markers are missing or refer to unknown passages. Review the evidence excerpts below.")
  
      # Show sources
      if result["sources"]:
          st.divider()
          st.caption("**Evidence passages:**")
          for s in result["sources"]:
              with st.expander(f"{s['citation']} {s['title']} — {s['section']}, page {s['page']}"):
                  st.write(s["excerpt"])
                  if s["source_url"]:
                      st.link_button("Open source page", s["source_url"])
  
      # ── NEW: Knowledge graph visualisation ────────────
      graph_paper_id = selected_paper_id
      if not graph_paper_id and result["sources"]:
          graph_paper_id = result["sources"][0]["paper_id"]
  
      if graph_paper_id:
          st.divider()
          st.caption("**Knowledge graph — concepts related to your question:**")
          cols = st.columns(4)
          cols[0].caption("🔴 Paper")
          cols[1].caption("🟡 Matched concept")
          cols[2].caption("🔵 Author")
          cols[3].caption("Gold border = question match")
          
          # Pass the actual question — graph adapts to it
          graph_html = build_graph_for_question(prompt)
          if graph_html:
              components.html(graph_html, height=510, scrolling=False)
            
    # Save to session state
    full_response = result["answer"]
    if result["sources"]:
        src_text = ", ".join(
            f"{s['citation']} {s['title']} (page {s['page']})"
            for s in result["sources"]
        )
        full_response += f"\n\n**Evidence:** {src_text}"
    st.session_state.messages.append({"role": "assistant", "content": full_response})