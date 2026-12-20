import chromadb
from openai import OpenAI
from db.database import OPENAI_API_KEY, CHROMA_DIR, CHROMA_HOST, CHROMA_PORT, EMBEDDING_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)
if CHROMA_HOST:
    chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
else:
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)

def get_or_create_collection(name: str):
    return chroma_client.get_or_create_collection(
        name=name, metadata={"hnsw:space": "cosine"}
    )

def embed_texts(texts: list[str]) -> list[list[float]]:
    resp = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [item.embedding for item in resp.data]

def store_chunks_in_chromadb(chunks: list[dict], paper_id: str) -> int:
    collection = get_or_create_collection("paper_chunks")
    batch_size, total = 50, 0
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i+batch_size]
        texts = [c["text"] for c in batch]
        metas = [c["metadata"] for c in batch]
        ids = [f"{paper_id}_chunk_{i+j}" for j,_ in enumerate(batch)]
        print(f"Embedding batch {i//batch_size+1}...")
        embeddings = embed_texts(texts)
        collection.add(documents=texts, embeddings=embeddings, metadatas=metas, ids=ids)
        total += len(batch)
    print(f"Stored {total} chunks in ChromaDB")
    return total

def store_abstract_in_chromadb(paper_id: str, abstract: str, metadata: dict):
    if not abstract or len(abstract.strip()) < 20: return
    collection = get_or_create_collection("abstracts_only")
    embeddings = embed_texts([abstract])
    collection.add(documents=[abstract], embeddings=embeddings,
                   metadatas=[metadata], ids=[f"{paper_id}_abstract"])
    print("Stored abstract in ChromaDB")