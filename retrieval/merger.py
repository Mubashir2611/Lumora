from retrieval.vector_search import search_chunks
from retrieval.graph_search import get_graph_context
from qa.citations import build_sources

def get_context_for_question(
    question: str,
    paper_id: str = None,
    n_chunks: int = 5
) -> dict:
    """
    Main retrieval function. Combines ChromaDB + Neo4j context.

    Returns a dict with:
    - chunks: list of relevant text chunks from ChromaDB
    - graph_context: paper metadata + related papers from Neo4j
    - chunks_text: formatted string of chunks for the prompt
    - sources: list of unique sources for citation
    """
    # Step 1: Vector search — find relevant text chunks
    chunks = search_chunks(question, paper_id=paper_id, n_results=n_chunks)

    # Step 2: Graph search — get paper context from Neo4j
    graph_context = ""
    if paper_id:
        graph_context = get_graph_context(paper_id, question)
    elif chunks:
        # Use paper_id from the top chunk if no specific paper given
        top_paper_id = chunks[0].get("paper_id")
        if top_paper_id:
            graph_context = get_graph_context(top_paper_id, question)

    # Step 3: Format chunks into a readable string for the prompt
    sources = build_sources(chunks)
    chunks_parts = []
    for source in sources:
        chunks_parts.append(
            f"{source['citation']} From '{source['title']}' "
            f"(Section: {source['section']}, Page {source['page']}):\n"
            f"{source['excerpt']}"
        )
    chunks_text = "\n\n".join(chunks_parts)

    return {
        "chunks": chunks,
        "graph_context": graph_context,
        "chunks_text": chunks_text,
        "sources": sources
    }