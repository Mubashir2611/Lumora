import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Text, DateTime, ARRAY, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from db.database import Base

class Paper(Base):
    __tablename__ = "papers"

    paper_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(500), nullable=False)
    authors = Column(String, nullable=True)
    year = Column(Integer)
    abstract = Column(Text)
    doi = Column(String(200), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    journal = Column(String(300))
    file_path = Column(String(500))
    status = Column(String(50), default="processing")
    error_message = Column(Text)
    ingested_at = Column(DateTime, default=datetime.utcnow)

class Annotation(Base):
    """
    Stores user notes on specific papers.
    Example: "This paper proves attention is O(n^2) in section 3.2"
    Annotations are retrieved alongside paper chunks during QA.
    """
    __tablename__ = "annotations"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    paper_id = Column(String, nullable=False, index=True)
    content = Column(Text, nullable=False) # the actual note text
    created_at = Column(DateTime, default=datetime.utcnow)


class QuestionHistory(Base):
    """
    Records every question asked with its paper context and timestamp.
    Used to avoid re-explaining things already covered,
    and to show users what they've already explored.
    """
    __tablename__ = "question_history"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question = Column(Text, nullable=False)
    paper_id = Column(String, nullable=True) # which paper the question was about
    answer_summary = Column(Text, nullable=True) # first 300 chars of answer
    asked_at = Column(DateTime, default=datetime.utcnow, index=True)       