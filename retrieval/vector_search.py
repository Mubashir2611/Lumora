from ingestion.embedder import embed_texts, get_or_create_collection
from retrieval.hybrid import query_terms, reciprocal_rank_fusion

def search_chunks(question: str, paper_id: str = None, n_results: int = 5) -> list[dict]:
    """
    Converts question to embedding vector and finds the most
    semantically similar chunks in ChromaDB.

    If paper_id given: searches only chunks from that paper.
    If no paper_id: searches across ALL papers in the library.
    """
    collection = get_or_create_collection("paper_chunks")
    question_vector = embed_texts([question])[0]

    # Build where filter if paper_id provided
    where = {"paper_id": paper_id} if paper_id else None

    collection_size = collection.count()
    if collection_size == 0:
        return []

    results = collection.query(
        query_embeddings=[question_vector],
        n_results=min(max(n_results * 3, n_results), collection_size),
        where=where,
        include=["documents", "metadatas", "distances"]
    )

    vector_ranking = []
    for chunk_id, doc, meta, distance in zip(
        results["ids"][0],
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0]
    ):
        vector_ranking.append({
            "id": chunk_id,
            "text": doc,
            "metadata": meta or {},
            "vector_score": 1 - distance,
        })

    terms = query_terms(question)
    lexical_by_id = {}
    for term in terms:
        matches = collection.get(
            where=where,
            where_document={"$contains": term},
            limit=50,
            include=["documents", "metadatas"]
        )
        for chunk_id, doc, meta in zip(
            matches["ids"], matches["documents"], matches["metadatas"]
        ):
            candidate = lexical_by_id.setdefault(
                chunk_id, {"id": chunk_id, "text": doc, "metadata": meta or {}, "lexical_score": 0}
            )
            candidate["lexical_score"] += doc.lower().count(term)
    lexical_ranking = sorted(
        lexical_by_id.values(),
        key=lambda item: (-item["lexical_score"], item["id"])
    )
    ranked = reciprocal_rank_fusion([vector_ranking, lexical_ranking], n_results)

    return [{
        "text": item["text"],
        "source": "hybrid",
        "title": item["metadata"].get("title", "Unknown"),
        "section": item["metadata"].get("section", ""),
        "page": item["metadata"].get("page", ""),
        "paper_id": item["metadata"].get("paper_id", ""),
        "source_url": item["metadata"].get("source_url", ""),
        "score": item["score"],
        "vector_score": item.get("vector_score"),
    } for item in ranked]