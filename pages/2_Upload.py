import os
import tempfile
import uuid

import streamlit as st
from chromadb.errors import ChromaError
from neo4j.exceptions import Neo4jError
from openai import APIError
from sqlalchemy.exc import SQLAlchemyError

from db.database import SessionLocal
from db.schema import Paper
from graph.paper_graph import add_paper_to_graph
from ingestion.chunker import create_chunks
from ingestion.document_parser import parse_document
from ingestion.embedder import store_abstract_in_chromadb, store_chunks_in_chromadb


st.set_page_config(page_title="Upload Research", page_icon="📤", layout="wide")
st.title("📤 Add research sources")
st.write("Import PDFs, DOCX and TXT files, or a public web page URL.")
st.caption("Scanned PDFs can be OCR'd when Tesseract is installed and PDF_OCR_ENABLED=true.")

uploaded_files = st.file_uploader(
    "Choose documents",
    type=["pdf", "docx", "txt"],
    accept_multiple_files=True
)
source_url = st.text_input("Or import a public web page URL", placeholder="https://example.org/research-paper")


def _year_value(value):
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def _ingest(parsed):
    meta = parsed["metadata"]
    db = SessionLocal()
    try:
        doi = meta.get("doi")
        if doi:
            existing = db.query(Paper).filter(Paper.doi == doi).first()
            if existing:
                return {"duplicate": existing.title or "Untitled", "chunks": 0}
        source_url = meta.get("source_url")
        if source_url:
            existing = db.query(Paper).filter(Paper.file_path == source_url).first()
            if existing:
                return {"duplicate": existing.title or "Untitled", "chunks": 0}

        paper_id = str(uuid.uuid4())
        chunks = create_chunks(parsed["pages"], meta, paper_id)
        if not chunks:
            raise ValueError("No searchable text chunks were created from this source.")
        store_chunks_in_chromadb(chunks, paper_id)
        store_abstract_in_chromadb(
            paper_id,
            meta.get("abstract", ""),
            {"paper_id": paper_id, "title": meta.get("title", "")}
        )

        paper = Paper(
            paper_id=paper_id,
            title=meta.get("title") or "Untitled",
            authors=", ".join(
                [meta["authors"]] if isinstance(meta.get("authors"), str)
                else (meta.get("authors") or [])
            ),
            year=_year_value(meta.get("year")),
            abstract=meta.get("abstract"),
            doi=doi,
            file_path=source_url
        )
        db.add(paper)
        db.flush()
        all_papers = [
            {"paper_id": str(row.paper_id), "title": row.title or ""}
            for row in db.query(Paper).all()
        ]
        add_paper_to_graph(paper_id, meta, parsed["pages"], all_papers)
        paper.status = "complete"
        db.commit()
        return {"title": paper.title, "chunks": len(chunks)}
    finally:
        db.close()


if st.button("🚀 Process sources", type="primary", disabled=not uploaded_files and not source_url.strip()):
    with tempfile.TemporaryDirectory() as temp_dir:
        sources = []
        for index, uploaded_file in enumerate(uploaded_files or []):
            extension = os.path.splitext(uploaded_file.name)[1].lower()
            temp_path = os.path.join(temp_dir, f"{index}{extension}")
            with open(temp_path, "wb") as temp_file:
                temp_file.write(uploaded_file.getvalue())
            sources.append((temp_path, uploaded_file.name))
        if source_url.strip():
            sources.append((source_url.strip(), source_url.strip()))

        progress = st.progress(0, text="Starting imports...")
        for index, (source, label) in enumerate(sources):
            try:
                parsed = parse_document(source)
                result = _ingest(parsed)
                if "duplicate" in result:
                    st.info(f"Already in your library: {result['duplicate']}")
                else:
                    st.success(f"Added **{result['title']}** ({result['chunks']} searchable passages).")
            except (
                ValueError, RuntimeError, OSError, APIError, ChromaError,
                Neo4jError, SQLAlchemyError
            ) as exc:
                st.error(f"Could not import {label}: {exc}")
            progress.progress((index + 1) / len(sources), text=f"Processed {index + 1} of {len(sources)}")
