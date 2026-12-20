import logging

from db.database import SessionLocal
from db.schema import Paper
from graph.paper_graph import add_paper_to_graph
from ingestion.chunker import create_chunks
from ingestion.document_parser import parse_document
from ingestion.embedder import store_abstract_in_chromadb, store_chunks_in_chromadb


logger = logging.getLogger(__name__)


def process_paper_background(paper_id: str, file_path: str):
    db = SessionLocal()
    try:
        paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
        if not paper:
            raise ValueError(f"Paper record {paper_id} no longer exists.")

        result = parse_document(file_path)
        metadata = result["metadata"]
        doi = metadata.get("doi")
        existing = db.query(Paper).filter(
            Paper.doi == doi,
            Paper.paper_id != paper_id
        ).first() if doi else None
        if existing:
            paper.status = "duplicate"
            paper.title = existing.title
            paper.error_message = f"Duplicate DOI: {doi}"
            db.commit()
            return

        chunks = create_chunks(result["pages"], metadata, paper_id)
        if not chunks:
            raise ValueError("No searchable text chunks were created from this source.")
        store_chunks_in_chromadb(chunks, paper_id)
        store_abstract_in_chromadb(
            paper_id,
            metadata.get("abstract", ""),
            {
                "paper_id": paper_id,
                "title": metadata.get("title", ""),
                "year": str(metadata.get("year", ""))
            }
        )

        authors = metadata.get("authors") or []
        if isinstance(authors, str):
            authors = [authors]
        try:
            year = int(metadata["year"]) if metadata.get("year") else None
        except (TypeError, ValueError):
            year = None

        paper.title = metadata.get("title") or "Untitled"
        paper.authors = ", ".join(authors)
        paper.year = year
        paper.abstract = metadata.get("abstract", "")
        paper.doi = doi
        paper.status = "processing"
        paper.error_message = None
        db.commit()

        all_papers = [
            {"paper_id": str(row.paper_id), "title": row.title or ""}
            for row in db.query(Paper).all()
        ]
        add_paper_to_graph(paper_id, metadata, result["pages"], all_papers)
        paper.status = "complete"
        db.commit()
    except Exception as exc:
        db.rollback()
        paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
        if paper:
            paper.status = "failed"
            paper.error_message = str(exc)[:1000]
            db.commit()
        logger.exception("Paper processing failed for %s", paper_id)
        raise
    finally:
        db.close()
