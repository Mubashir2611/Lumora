from memory.memory_manager import memory_manager
from db.database import engine
from db import schema

# Create the new DB tables
schema.Base.metadata.create_all(bind=engine)
print("Tables created: annotations, question_history")

PAPER_ID = "test-paper-001"

# Test 1: Add an annotation
memory_manager.add_annotation(PAPER_ID, "Scaled dot-product attention divides by sqrt(dk) for stability")
memory_manager.add_annotation(PAPER_ID, "8 attention heads used in the base model")
print("Annotations saved")

# Test 2: Simulate a conversation
memory_manager.before_question("What is multi-head attention?")
memory_manager.after_answer(
    question="What is multi-head attention?",
    answer="Multi-head attention splits queries, keys and values into h heads...",
    paper_id=PAPER_ID
)

memory_manager.before_question("How is positional encoding added?")
memory_manager.after_answer(
    question="How is positional encoding added?",
    answer="Positional encodings are added to the input embeddings using sin/cos...",
    paper_id=PAPER_ID
)

# Test 3: Get full context — this is what Phase 5 will use
print("\n=== Full context for next question ===")
context = memory_manager.get_full_context(PAPER_ID, "What is the feed-forward network?")
print(context)

# Test 4: Start new session — keeps history and annotations
memory_manager.new_session()
print("\nNew session started. Annotations and history still in DB.")
new_context = memory_manager.get_full_context(PAPER_ID, "New question")
print("Context after new session (session buffer cleared):")
print(new_context)