from qa.qa_chain import ask
from graph.neo4j_client import verify_connection

if not verify_connection():
    print("Start Neo4j Desktop first!")
    exit()

# Test 1: Ask about attention mechanism
result = ask("How does the attention mechanism work?")
print("\n=== ANSWER ===")
print(result["answer"])
print("\n=== SOURCES ===")
for s in result["sources"]:
    print(f" - {s['title']}, page {s['page']}")

# Test 2: Follow-up question (uses memory context)
print("\n=== FOLLOW-UP ===")
result2 = ask("What is the advantage of multi-head attention over single-head?")
print(result2["answer"])
