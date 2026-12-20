from langchain_text_splitters import RecursiveCharacterTextSplitter
import tiktoken

encoding = tiktoken.get_encoding("cl100k_base")

def count_tokens(text: str) -> int:
    return len(encoding.encode(text))

def create_chunks(pages: list[dict], paper_metadata: dict, paper_id: str) -> list[dict]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=600,
        chunk_overlap=80,
        length_function=count_tokens,
        separators=["\n\n", "\n", ". ", " ", ""]
    )
    all_chunks = []
    for page in pages:
        text = page["text"]
        if not text.strip():
            continue
        for chunk_text in splitter.split_text(text):
            if len(chunk_text.strip()) < 50: continue
            all_chunks.append({
                "text": chunk_text,
                "metadata": {
                    "paper_id": paper_id,
                    "section": page["section"],
                    "page": page["page"],
                    "title": paper_metadata.get("title",""),
                    "authors": ", ".join(paper_metadata.get("authors",[])),
                    "year": str(paper_metadata.get("year","")),
                    "source_url": paper_metadata.get("source_url", ""),
                    "token_count": count_tokens(chunk_text)
                }
            })
    print(f"Created {len(all_chunks)} chunks")
    return all_chunks