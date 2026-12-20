from graph.neo4j_client import get_session

def get_graph_context(paper_id: str, question: str) -> str:
    """
    Pulls graph-based context for a paper from Neo4j.
    Returns a formatted string ready to inject into the prompt.

    Includes:
    - Paper title, year, authors
    - Key concepts the paper covers
    - Related papers from the library (shared concepts)
    """
    with get_session() as session:
        # Get paper metadata + authors + concepts in one query
        result = session.run("""
            MATCH (p:Paper {paper_id: $id})
            OPTIONAL MATCH (p)-[:WRITTEN_BY]->(a:Author)
            OPTIONAL MATCH (p)-[:COVERS]->(c:Concept)
            RETURN p.title AS title, p.year AS year,
                   collect(DISTINCT a.name) AS authors,
                   collect(DISTINCT c.name) AS concepts
        """, id=paper_id).single()

        if not result:
            return ""

        # Get related papers from library
        related = session.run("""
            MATCH (p:Paper {paper_id: $id})-[:COVERS]->(c:Concept)
            <-[:COVERS]-(other:Paper)
            WHERE other.paper_id <> $id
            RETURN other.title AS title,
                   count(DISTINCT c) AS shared
            ORDER BY shared DESC LIMIT 3
        """, id=paper_id).data()

    # Build context string
    parts = [f"Paper: {result['title']} ({result['year']})"]

    if result['authors']:
        parts.append(f"Authors: {', '.join(result['authors'][:5])}")

    if result['concepts']:
        parts.append(f"Key concepts: {', '.join(result['concepts'][:6])}")

    if related:
        rel_titles = [r['title'][:60] for r in related]
        parts.append(f"Related papers in your library: {'; '.join(rel_titles)}")

    return "\n".join(parts)