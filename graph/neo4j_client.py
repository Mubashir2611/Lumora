import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
if not NEO4J_PASSWORD:
    raise RuntimeError("NEO4J_PASSWORD must be set before starting the application.")

# Create a single driver instance reused across the app
# GraphDatabase.driver() is thread-safe — create once, use everywhere
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

def get_session():
    """Returns a new Neo4j session. Always close after use."""
    return driver.session()

def verify_connection() -> bool:
    """Tests the connection. Returns True if Neo4j is reachable."""
    try:
        driver.verify_connectivity()
        print("Neo4j connected successfully")
        return True
    except Exception as e:
        print(f"Neo4j connection failed: {e}")
        return False

def create_indexes():
    """
    Creates indexes on node properties for fast lookups.
    Without indexes, every query scans ALL nodes — very slow at scale.
    With indexes, Neo4j jumps directly to the matching node.

    Run this once when the app starts. Neo4j ignores it if already exists.
    """
    with get_session() as session:
        # Index Paper by paper_id — used in every lookup
        session.run("CREATE INDEX paper_id IF NOT EXISTS FOR (p:Paper) ON (p.paper_id)")
        # Index Paper by doi — used for deduplication
        session.run("CREATE INDEX paper_doi IF NOT EXISTS FOR (p:Paper) ON (p.doi)")
        # Index Concept by name — used for concept linking
        session.run("CREATE INDEX concept_name IF NOT EXISTS FOR (c:Concept) ON (c.name)")
        # Index Author by name — used for deduplication
        session.run("CREATE INDEX author_name IF NOT EXISTS FOR (a:Author) ON (a.name)")
        print("Neo4j indexes created/verified")