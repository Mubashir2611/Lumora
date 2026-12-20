import json, re
from openai import OpenAI
from graph.neo4j_client import get_session
from db.database import OPENAI_API_KEY, LLM_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)

def create_paper_node(paper_id: str, metadata: dict):
    """
    Creates a Paper node in Neo4j using MERGE.

    MERGE = "create if not exists, update if exists"
    This means you can safely call this multiple times — no duplicates.

    Cypher breakdown:
     MERGE (p:Paper {paper_id: $paper_id})
     → Find or create a node with label "Paper" and this paper_id
     SET p += $props
     → Set/update all properties from the dict
     RETURN p
     → Return the node
    """
    with get_session() as session:
        session.run("""
            MERGE (p:Paper {paper_id: $paper_id})
            SET p.title = $title,
                p.year = $year,
                p.doi = $doi,
                p.journal = $journal,
                p.abstract = $abstract
            RETURN p
        """,
        paper_id=paper_id,
        title=metadata.get("title", "Unknown"),
        year=metadata.get("year"),
        doi=metadata.get("doi", ""),
        journal=metadata.get("journal", ""),
        abstract=metadata.get("abstract", ""))
        print(f"Created Paper node: {metadata.get('title', 'Unknown')[:50]}")

def create_author_nodes(paper_id: str, authors: list[str]):
    """
    Creates Author nodes and WRITTEN_BY edges.

    For each author:
     1. MERGE Author node (won't duplicate if author wrote multiple papers)
     2. MERGE WRITTEN_BY edge from Paper to Author

    This means if "Vaswani" wrote 3 papers, there's 1 Author node
    with 3 WRITTEN_BY edges pointing to it.
    """
    with get_session() as session:
        for author in authors:
            author = author.strip()
            if not author:
                continue
            session.run("""
                MATCH (p:Paper {paper_id: $paper_id})
                MERGE (a:Author {name: $name})
                MERGE (p)-[:WRITTEN_BY]->(a)
            """, paper_id=paper_id, name=author)
        print(f"Created {len(authors)} Author nodes and WRITTEN_BY edges")

def extract_concepts_with_llm(abstract: str) -> list[str]:
    """
    Extracts 6-8 key technical concepts from the abstract.
    Uses a simpler prompt that always returns a JSON array directly.
    """
    # If abstract is too short, use a fallback extraction from title
    if not abstract or len(abstract.strip()) < 20:
        print(f" Abstract too short ({len(abstract) if abstract else 0} chars) — skipping concept extraction")
        return []

    print(f" Extracting concepts from {len(abstract)}-char abstract...")

    # Simpler prompt — ask for a JSON array directly, no wrapper object
    prompt = f"""You are a research paper analyzer. Extract exactly 6 key technical concepts from this abstract. Return ONLY a valid JSON array of strings like this: ["concept one", "concept two", "concept three", "concept four", "concept five", "concept six"] Do not return any other text, explanation, or wrapper. Just the JSON array. Abstract: {abstract[:800]}"""

    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            # Remove response_format — let it return plain array
            max_tokens=200
        )
        content = resp.choices[0].message.content.strip()
        print(f" LLM response: {content[:100]}")

        # Clean up — remove markdown backticks if present
        content = content.replace("```json", "").replace("```", "").strip()

        # Parse the JSON
        parsed = json.loads(content)

        # Handle both array and object responses
        if isinstance(parsed, list):
            concepts = [str(c).lower().strip() for c in parsed if c]
            print(f" Extracted {len(concepts)} concepts: {concepts[:3]}...")
            return concepts[:8]
        elif isinstance(parsed, dict):
            # Try common keys
            for key in ["concepts", "keywords", "topics", "results"]:
                if key in parsed and isinstance(parsed[key], list):
                    concepts = [str(c).lower().strip() for c in parsed[key] if c]
                    print(f" Extracted {len(concepts)} concepts from key '{key}'")
                    return concepts[:8]
        print(" Could not parse concepts from response")
        return []

    except json.JSONDecodeError as e:
        print(f" JSON parse error: {e}")
        print(f" Raw content was: {content[:200]}")
        return []
    except Exception as e:
        print(f" Concept extraction error: {e}")
        return []


def normalize_concept(concept: str) -> str:
    """
    Normalizes concept strings so similar concepts merge into one node.
    "transformers" → "transformer"
    "attention mechanisms" → "attention mechanism"
    "neural networks" stays "neural network" etc.
    """
    concept = concept.lower().strip()
    # Remove trailing 's' from last word (simple singular form)
    words = concept.split()
    if words and words[-1].endswith('s') and len(words[-1]) > 4:
        words[-1] = words[-1][:-1] # "transformers" → "transformer"
    return ' '.join(words)



def create_concept_nodes(paper_id: str, abstract: str):
    """
    Extracts concepts from abstract and creates Concept nodes + COVERS edges.

    The key insight: if Paper A covers "attention mechanism" and Paper B also
    covers "attention mechanism", they share the SAME Concept node.
    This is how graph traversal finds related papers — they share concept nodes.

    Query: MATCH (p:Paper)-[:COVERS]->(c:Concept)
     <-[:COVERS]-(other:Paper) RETURN other
    = Find all other papers that cover the same concepts as this paper
    """
    concepts = extract_concepts_with_llm(abstract)
    if not concepts:
        print("No concepts extracted")
        return

    with get_session() as session:
        for concept in concepts:
            normalised = normalize_concept(concept)
            session.run("""
                MATCH (p:Paper {paper_id: $paper_id})
                MERGE (c:Concept {name: $name})
                MERGE (p)-[:COVERS]->(c)
            """, paper_id=paper_id, name=normalised)
        print(f"Created {len(concepts)} Concept nodes: {concepts[:3]}...")

def parse_references(pages: list[dict]) -> list[str]:
    """
    Finds the References section of the paper and extracts
    paper titles from it using regex patterns.

    This is a best-effort extraction — it won't catch every reference
    but gets 60-70% of them reliably without needing an external API.
    """
    ref_text = ""
    for page in pages:
        if page["section"].lower() == "references":
            ref_text += page["text"] + " "
    if not ref_text:
        return []

    # Extract titles: look for quoted text or capitalised multi-word phrases
    # after a number pattern like [1], [2], 1., 2. etc.
    titles = []
    lines = ref_text.split(".")
    for line in lines:
        line = line.strip()
        # Look for capitalised phrases that are 4+ words (likely paper titles)
        if len(line) > 20 and len(line) < 200:
            words = line.split()
            caps = sum(1 for w in words if w and w[0].isupper())
            if len(words) >= 4 and caps / len(words) > 0.5:
                titles.append(line.strip())
    return titles[:30] # cap at 30 references

def create_citation_edges(paper_id: str, pages: list[dict], all_papers_in_db: list[dict]):
    """
    Parses the References section and creates CITES edges to papers
    that are already in your library.

    For papers not in your library, creates a stub "ExternalPaper" node
    with just the title — so you can see what's cited even if you
    haven't read those papers yet.
    """
    ref_titles = parse_references(pages)
    if not ref_titles:
        print("No references found to link")
        return

    # Build a lookup of known papers by title (lowercase for matching)
    known = {p["title"].lower(): p["paper_id"] for p in all_papers_in_db if p.get("title")}
    linked = 0

    with get_session() as session:
        for title in ref_titles:
            title_lower = title.lower()
            # Check if this cited paper is in our library
            matched_id = None
            for known_title, known_id in known.items():
                # Simple substring match — catches partial title matches
                if len(title_lower) > 10 and title_lower[:20] in known_title:
                    matched_id = known_id
                    break
            if matched_id:
                # Paper is in library — create CITES edge between Paper nodes
                session.run("""
                    MATCH (p:Paper {paper_id: $paper_id})
                    MATCH (cited:Paper {paper_id: $cited_id})
                    MERGE (p)-[:CITES]->(cited)
                """, paper_id=paper_id, cited_id=matched_id)
                linked += 1
            else:
                # Not in library — create stub ExternalPaper node
                session.run("""
                    MATCH (p:Paper {paper_id: $paper_id})
                    MERGE (ext:ExternalPaper {title: $title})
                    MERGE (p)-[:CITES]->(ext)
                """, paper_id=paper_id, title=title[:200])
        print(f"Created citation edges: {linked} linked to library, {len(ref_titles)-linked} external")

def add_paper_to_graph(paper_id: str, metadata: dict, pages: list[dict], all_papers: list[dict]):
    """
    Main function — call this after every PDF upload.
    Runs all 4 graph operations in sequence:
    1. Create Paper node
    2. Create Author nodes + WRITTEN_BY edges
    3. Extract concepts + create Concept nodes + COVERS edges
    4. Parse references + create CITES edges
    """
    print(f"\nBuilding knowledge graph for: {metadata.get('title', 'Unknown')[:50]}")
    create_paper_node(paper_id, metadata)
    create_author_nodes(paper_id, metadata.get("authors", []))
    create_concept_nodes(paper_id, metadata.get("abstract", ""))
    create_citation_edges(paper_id, pages, all_papers)
    print("Graph build complete\n")

def get_related_papers(paper_id: str) -> list[dict]:
    """
    Finds papers related through shared OR similar concepts.
    Uses CONTAINS so "transformer" matches "transformers" and vice versa.
    """
    with get_session() as session:
        result = session.run("""
            MATCH (p:Paper {paper_id: $id})-[:COVERS]->(c1:Concept)
            MATCH (other:Paper)-[:COVERS]->(c2:Concept)
            WHERE other.paper_id <> $id
            AND (c1.name = c2.name
                 OR c1.name CONTAINS c2.name
                 OR c2.name CONTAINS c1.name)
            RETURN other.title AS title,
                   other.paper_id AS paper_id,
                   other.year AS year,
                   count(DISTINCT c1) AS shared_concepts
            ORDER BY shared_concepts DESC
            LIMIT 5
        """, id=paper_id)
        return [dict(r) for r in result]                    

def get_papers_by_concept(concept: str) -> list[dict]:
    """
    Finds all papers you've read that cover a given concept.
    Used to answer: "What have I read about transformers?"
    """
    with get_session() as session:
        result = session.run("""
            MATCH (p:Paper)-[:COVERS]->(c:Concept)
            WHERE toLower(c.name) CONTAINS toLower($concept)
            RETURN p.title AS title, p.year AS year,
                   p.paper_id AS paper_id, c.name AS matched_concept
            ORDER BY p.year DESC
        """, concept=concept)
        return [dict(r) for r in result]