import os
import uuid
import zipfile
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from redis.exceptions import RedisError
import httpx
import chromadb.errors

from db.database import get_db, UPLOAD_DIR
from db.schema import Paper
from ingestion.embedder import chroma_client
from ingestion.jobs import process_paper_background
from ingestion.queue import ingestion_queue, redis_connection
from qa.qa_chain import ask
from graph.neo4j_client import verify_connection


router = APIRouter()
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

class PaperResponse(BaseModel):
    paper_id: str
    title: str
    status: str
    message: str
    job_id: Optional[str] = None


@router.get("/health/live")
def liveness():
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    checks = {"postgres": False, "neo4j": False, "chroma": False, "redis": False}
    try:
        db.execute(text("SELECT 1"))
        checks["postgres"] = True
    except SQLAlchemyError:
        checks["postgres"] = False
    checks["neo4j"] = verify_connection()
    try:
        chroma_client.heartbeat()
        checks["chroma"] = True
    except (chromadb.errors.ChromaError, httpx.HTTPError):
        checks["chroma"] = False
    try:
        redis_connection.ping()
        checks["redis"] = True
    except RedisError:
        checks["redis"] = False
    if not all(checks.values()):
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": checks}
        )
    return {"status": "ready", "checks": checks}


@router.post("/papers/upload", response_model=PaperResponse)
async def upload_paper(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = file.filename or ""
    extension = os.path.splitext(filename)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        await file.close()
        raise HTTPException(400, "Supported uploads are PDF, DOCX, and TXT.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        await file.close()
        raise HTTPException(413, "File size exceeds the 25 MB upload limit.")
    await file.close()
    if not content:
        raise HTTPException(400, "The uploaded file is empty.")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(400, "The uploaded file is not a valid PDF.")
    if extension == ".docx" and not zipfile.is_zipfile(BytesIO(content)):
        raise HTTPException(400, "The uploaded file is not a valid DOCX document.")

    paper_id = str(uuid.uuid4())
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, f"{paper_id}{extension}")
    with open(file_path, "wb") as buffer:
        buffer.write(content)
    paper = Paper(paper_id=paper_id, title=filename, file_path=file_path, status="processing")
    db.add(paper)
    db.commit()
    try:
        job = ingestion_queue.enqueue(
            process_paper_background,
            paper_id,
            file_path,
            job_timeout=1800
        )
    except RedisError as exc:
        paper.status = "failed"
        paper.error_message = "The ingestion queue is unavailable."
        db.commit()
        raise HTTPException(503, "The ingestion queue is unavailable.") from exc
    return PaperResponse(
        paper_id=paper_id,
        title=filename,
        status="processing",
        message="Upload queued",
        job_id=job.id
    )

@router.get("/papers")
def list_papers(
    year: Optional[int] = None,
    author: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Paper)
    if year is not None:
        query = query.filter(Paper.year == year)
    if author:
        query = query.filter(Paper.authors.ilike(f"%{author}%"))
    papers = query.order_by(Paper.ingested_at.desc()).all()
    return [{
        "paper_id": str(p.paper_id),
        "title": p.title,
        "year": p.year,
        "status": p.status,
        "error_message": p.error_message
    } for p in papers]


@router.get("/papers/{paper_id}")
def get_paper(paper_id: str, db: Session = Depends(get_db)):
    try:
        uuid.UUID(paper_id)
    except ValueError as exc:
        raise HTTPException(400, "paper_id must be a UUID.") from exc
    paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
    if not paper:
        raise HTTPException(404, "Paper not found.")
    return {
        "paper_id": str(paper.paper_id),
        "title": paper.title,
        "authors": paper.authors,
        "year": paper.year,
        "abstract": paper.abstract,
        "doi": paper.doi,
        "status": paper.status,
        "error_message": paper.error_message,
        "source_url": paper.file_path if paper.file_path and paper.file_path.startswith(("http://", "https://")) else None,
    }


# Add this endpoint at the bottom of routes.py:
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    paper_id: Optional[uuid.UUID] = None
    conversation_id: Optional[uuid.UUID] = None

@router.post("/ask")
async def ask_question(request: AskRequest):
    """
    The main QA endpoint. Takes a question, returns an answer.
    Optionally scoped to a specific paper via paper_id.
    """
    if not request.question.strip():
        raise HTTPException(400, "Question cannot be empty")
    conversation_id = request.conversation_id or uuid.uuid4()
    result = ask(
        question=request.question,
        paper_id=str(request.paper_id) if request.paper_id else None,
        session_id=str(conversation_id)
    )
    result["conversation_id"] = str(conversation_id)
    return result