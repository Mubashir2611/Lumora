from db.database import SessionLocal
from db.schema import Annotation
from datetime import datetime

def save_annotation(paper_id: str, content: str) -> dict:
    """
    Saves a user note about a specific paper to PostgreSQL.
    Call this when user says something like:
    "Note: The attention formula uses sqrt(dk) for stability"
    """
    db = SessionLocal()
    try:
        ann = Annotation(paper_id=paper_id, content=content.strip())
        db.add(ann)
        db.commit()
        db.refresh(ann)
        print(f"Saved annotation for paper {paper_id[:8]}...")
        return {"id": str(ann.id), "content": ann.content, "created_at": ann.created_at.isoformat()}
    finally:
        db.close()

def get_annotations(paper_id: str) -> list[dict]:
    """
    Retrieves all annotations for a specific paper.
    Called during QA to inject your notes into the prompt context.
    """
    db = SessionLocal()
    try:
        anns = db.query(Annotation).filter(
            Annotation.paper_id == paper_id
        ).order_by(Annotation.created_at.desc()).all()
        return [{"id": str(a.id), "content": a.content,
                  "created_at": a.created_at.isoformat()} for a in anns]
    finally:
        db.close()


def get_annotations_as_string(paper_id: str) -> str:
    """Returns annotations formatted for prompt injection."""
    anns = get_annotations(paper_id)
    if not anns:
        return ""
    lines = ["Your notes on this paper:"]
    for a in anns:
        lines.append(f"- {a['content']}")
    return "\n".join(lines)

def delete_annotation(annotation_id: str) -> bool:
    """Deletes a note by its ID. Returns True if deleted."""
    db = SessionLocal()
    try:
        ann = db.query(Annotation).filter(Annotation.id == annotation_id).first()
        if ann:
            db.delete(ann)
            db.commit()
            return True
        return False
    finally:
        db.close()