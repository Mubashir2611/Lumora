from ingestion.pdf_parser import parse_pdf
from ingestion.chunker import create_chunks
from ingestion.embedder import store_chunks_in_chromadb, store_abstract_in_chromadb
from graph.neo4j_client import verify_connection, create_indexes
from graph.paper_graph import add_paper_to_graph, get_related_papers, get_papers_by_concept
import uuid

# ── Step 1: verify Neo4j ─────────────────────────────────
if not verify_connection():
    print("Start Neo4j Desktop first!")
    exit()
create_indexes()

# ── Helper: process one PDF fully ───────────────────────
def process_paper(pdf_path: str, all_papers: list) -> dict:
    """Parse, chunk, embed, and graph one paper. Returns its metadata."""
    print(f"\n{'='*50}")
    print(f"Processing: {pdf_path}")
    print(f"{'='*50}")

    paper_id = str(uuid.uuid4())
    result = parse_pdf(pdf_path)
    meta = result["metadata"]

    # Chunk + embed
    chunks = create_chunks(result["pages"], meta, paper_id)
    store_chunks_in_chromadb(chunks, paper_id)
    store_abstract_in_chromadb(
        paper_id, meta.get("abstract", ""),
        {"paper_id": paper_id, "title": meta.get("title", "")}
    )

    # Build knowledge graph
    add_paper_to_graph(paper_id, meta, result["pages"], all_papers)

    # Return info so next paper can reference this one for citations
    return {"paper_id": paper_id, "title": meta.get("title", "")}

# ── Step 2: process paper 1 ─────────────────────────────
all_papers = [] # grows as we add papers
paper1 = process_paper("test_paper.pdf", all_papers)
all_papers.append(paper1)

# ── Step 3: process paper 2 (BERT) ──────────────────────
paper2 = process_paper("test_paper2.pdf", all_papers)
all_papers.append(paper2)

# ── Step 4: test cross-paper queries ────────────────────
print("\n\n========== RESULTS ==========")

print("\n--- All papers about 'attention' ---")
for p in get_papers_by_concept("attention"):
    print(f" {p['title'][:55]} | {p['matched_concept']}")

print("\n--- All papers about 'transformer' ---")
for p in get_papers_by_concept("transformer"):
    print(f" {p['title'][:55]} | {p['matched_concept']}")

print(f"\n--- Papers related to: {paper1['title'][:40]} ---")
for p in get_related_papers(paper1["paper_id"]):
    print(f" {p['title'][:55]} | {p['shared_concepts']} shared concepts")

print(f"\n--- Papers related to: {paper2['title'][:40]} ---")
for p in get_related_papers(paper2["paper_id"]):
    print(f" {p['title'][:55]} | {p['shared_concepts']} shared concepts")