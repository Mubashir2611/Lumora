import streamlit as st
from db.database import SessionLocal
from db.schema import Paper
from memory.memory_manager import memory_manager
from memory.annotation_store import get_annotations, delete_annotation

st.set_page_config(page_title="Annotations", page_icon="📝", layout="wide")
st.title("📝 Annotations")
st.write("Save permanent notes on any paper. These are injected into every future question about that paper.")

# Paper selector
db = SessionLocal()
papers = db.query(Paper).order_by(Paper.created_at.desc()).all()
db.close()

if not papers:
    st.info("Upload a paper first before adding annotations.")
else:
    paper_map = {(p.title or "Untitled")[:50]: str(p.paper_id) for p in papers}
    selected = st.selectbox("Select paper", list(paper_map.keys()))
    paper_id = paper_map[selected]
    st.divider()

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("Add a note")
        note_text = st.text_area("Your note",
            placeholder="e.g. Section 3.2 explains why sqrt(dk) prevents vanishing gradients",
            height=120)
        if st.button("💾 Save note", type="primary"):
            if note_text.strip():
                memory_manager.add_annotation(paper_id, note_text)
                st.success("Note saved!")
                st.rerun()
            else:
                st.warning("Please enter a note first.")

    with col2:
        st.subheader("Saved notes")
        annotations = get_annotations(paper_id)
        if not annotations:
            st.info("No notes yet for this paper.")
        else:
            notes_export = "\n\n".join(
                f"- {ann['created_at'][:10]}: {ann['content']}" for ann in annotations
            )
            st.download_button(
                "Export notes as Markdown",
                data=f"# Notes: {selected}\n\n{notes_export}",
                file_name="paper-notes.md",
                mime="text/markdown"
            )
            for ann in annotations:
                with st.container(border=True):
                    st.write(ann["content"])
                    st.caption(ann["created_at"][:10])
                    if st.button("🗑 Delete", key=ann["id"]):
                        delete_annotation(ann["id"])
                        st.rerun()