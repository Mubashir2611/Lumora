from ingestion.pdf_parser import parse_pdf
from ingestion.chunker import create_chunks
from ingestion.embedder import store_chunks_in_chromadb, store_abstract_in_chromadb, embed_texts, get_or_create_collection
import uuid, chromadb
from db.database import CHROMA_DIR

PAPER_ID = str(uuid.uuid4())
result = parse_pdf("test_paper.pdf")
chunks = create_chunks(result["pages"], result["metadata"], PAPER_ID)
store_chunks_in_chromadb(chunks, PAPER_ID)
store_abstract_in_chromadb(PAPER_ID, result["metadata"].get("abstract",""), {"paper_id":PAPER_ID,"title":result["metadata"].get("title","")})


# --- search test ---
cc = chromadb.PersistentClient(path=CHROMA_DIR)
col = cc.get_collection("paper_chunks")
q = embed_texts(["How does attention mechanism work?"])[0]
r = col.query(query_embeddings=[q], n_results=2)

for doc,meta in zip(r["documents"][0], r["metadatas"][0]):
  print(meta["title"], "|", meta["section"], "| page", meta["page"])
  print(doc[:150], "\n")