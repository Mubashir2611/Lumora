from db.database import SessionLocal
from db.schema import QuestionHistory

def save_question(question: str, paper_id: str = None, answer_summary: str = None) -> dict:
    """
    Records a question to PostgreSQL.
    Call this every time the user asks the QA system a question.
    answer_summary = first 300 chars of the answer (stored for context).
    """
    db = SessionLocal()
    try:
        q = QuestionHistory(
            question=question.strip(),
            paper_id=paper_id,
            answer_summary=answer_summary[:300] if answer_summary else None
        )
        db.add(q)
        db.commit()
        return {"id": str(q.id), "question": q.question}
    finally:
        db.close()


def get_recent_questions(paper_id: str = None, limit: int = 5) -> list[dict]:
    """
    Returns the most recent questions asked.
    If paper_id given, returns questions for that specific paper only.
    """
    db = SessionLocal()
    try:
        query = db.query(QuestionHistory)
        if paper_id:
            query = query.filter(QuestionHistory.paper_id == paper_id)
        questions = query.order_by(QuestionHistory.asked_at.desc()).limit(limit).all()
        return [{"id": str(q.id), "question": q.question,
                  "asked_at": q.asked_at.isoformat()} for q in questions]
    finally:
        db.close()


def get_history_as_string(paper_id: str = None, limit: int = 3) -> str:
    """Returns recent question history formatted for prompt injection."""
    questions = get_recent_questions(paper_id=paper_id, limit=limit)
    if not questions:
        return ""
    lines = ["Previously asked questions:"]
    for q in questions:
        lines.append(f"- {q['question']}")
    return "\n".join(lines)                