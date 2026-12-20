from memory.session_memory import session_memory
from memory.annotation_store import get_annotations_as_string, save_annotation
from memory.question_store import get_history_as_string, save_question


class MemoryManager:
    """
    Central memory manager — combines all 3 layers into one context string.

    Usage flow:
    1. User asks a question about a paper
    2. Call get_full_context(paper_id, question) to build the prompt context
    3. Pass context to QA chain alongside retrieved chunks
    4. After answer generated, call after_answer() to update memory
    """
    
    def get_full_context(
        self,
        paper_id: str,
        current_question: str,
        session_id: str = "default"
    ) -> str:
        """
        Builds a complete context string from all 3 memory layers.
        This is what gets injected into the QA prompt in Phase 5.

        Example output:
        ---
        Your notes on this paper:
        - Scaled dot-product attention uses sqrt(dk) for numerical stability

        Previously asked questions:
        - What is multi-head attention?

        Recent conversation:
        User: What is multi-head attention?
        Assistant: Multi-head attention splits the queries...
        ---
        """
        parts = []

        # Layer 1: User annotations (permanent, from PostgreSQL)
        annotations = get_annotations_as_string(paper_id)
        if annotations:
            parts.append(annotations)

        # Layer 2: Question history (permanent, from PostgreSQL)
        history = get_history_as_string(paper_id=paper_id, limit=3)
        if history:
            parts.append(history)

        # Layer 3: Session buffer (temporary, from RAM)
        session_ctx = session_memory.get_context_string(session_id)
        if session_ctx:
            parts.append(session_ctx)

        return "\n\n".join(parts)
    
    
    def before_question(self, question: str, session_id: str = "default"):
        """Call this when user asks a question — adds to session buffer."""
        session_memory.add_message("user", question, session_id)

    def after_answer(
        self,
        question: str,
        answer: str,
        paper_id: str = None,
        session_id: str = "default"
    ):
        """
        Call this after the QA chain generates an answer.
        1. Adds assistant response to session buffer
        2. Saves question to permanent history
        """
        session_memory.add_message("assistant", answer, session_id)
        save_question(question=question, paper_id=paper_id, answer_summary=answer)


    def add_annotation(self, paper_id: str, note: str) -> dict:
        """Saves a user note about a paper."""
        return save_annotation(paper_id=paper_id, content=note)

    def new_session(self, session_id: str = "default"):
        """Clears session buffer. Question history and annotations are kept."""
        session_memory.clear(session_id)
        print("Session cleared. History and annotations preserved.")

# Single global instance
memory_manager = MemoryManager()    