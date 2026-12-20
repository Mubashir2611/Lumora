# AI Research Assistant

An AI-powered workspace for organizing research papers, asking questions across your library, and exploring relationships between papers.

Import PDF, DOCX, and TXT documents or a public web page. The assistant indexes source passages, combines semantic and keyword retrieval, and generates answers with numbered citations and expandable evidence excerpts. A Neo4j knowledge graph shows related papers and concepts, while annotations and question history provide persistent research context.

## Features

- **Multi-source ingestion:** PDF, DOCX, TXT, and public web pages
- **Optional OCR:** extract text from scanned PDFs with Tesseract
- **Hybrid retrieval:** combine ChromaDB semantic search with keyword matches
- **Evidence-backed Q&A:** cite retrieved passages and inspect their source excerpts
- **Paper library:** search by title, author, or abstract; filter by publication year
- **Knowledge graph:** connect papers, authors, concepts, and citations with Neo4j
- **Research memory:** retain paper annotations, question history, and recent conversation context
- **Research workflows:** compare papers or draft literature reviews from evidence across two to four selected papers
- **Exports:** download conversations, annotations, and comparison reports as Markdown; export library data as CSV
- **FastAPI backend:** upload documents, ask questions, filter papers, and check service health

Citation markers point to passages retrieved for a response. They are useful for checking the evidence, but do not guarantee that each passage fully supports every claim.

## Architecture

```text
Streamlit UI ──┬── QA chain ─────┬── ChromaDB hybrid retrieval
               │                 ├── Neo4j graph context
               │                 ├── PostgreSQL annotations/history
               │                 └── OpenAI language model
               └── FastAPI service
```

| Component | Technology |
|---|---|
| UI | Streamlit |
| API | FastAPI + Uvicorn |
| Relational data | PostgreSQL + SQLAlchemy |
| Vector search | ChromaDB + OpenAI embeddings |
| Knowledge graph | Neo4j |
| PDF parsing | PyMuPDF |
| DOCX parsing | python-docx |
| Chunking | LangChain text splitters + tiktoken |
| Language model | OpenAI Chat Completions (default: `gpt-4o-mini`) |

## Project layout

```text
app.py                  Streamlit chat entry point
pages/
  1_Library.py          Search, filter, and export your paper library
  2_Upload.py           Import files and public web pages
  3_Annotations.py      Add and export paper notes
  4_Graph.py            Browse the knowledge graph
  5_Compare.py          Compare papers or draft literature reviews
api/
  main.py               FastAPI application
  routes.py             Upload, paper, ask, and health endpoints
db/                     PostgreSQL configuration and models
ingestion/              Document parsing, chunking, and embeddings
retrieval/              Vector/keyword search and graph context
graph/                  Neo4j operations and graph visualization
memory/                 Annotations, question history, and session memory
qa/                     Question-answering pipeline and citations
```

## Requirements

- Python 3.10+
- PostgreSQL
- Neo4j 5+
- An OpenAI API key
- Tesseract OCR, if you want OCR for scanned PDFs

## Setup

### 1. Install Python dependencies

From the project directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

For macOS/Linux, activate the environment with:

```bash
source venv/bin/activate
```

### 2. Configure PostgreSQL

Create a database named `research_db`:

```sql
CREATE DATABASE research_db;
```

### 3. Configure Neo4j

Create and start a Neo4j 5 database, then note its Bolt URI, username, and password. The default local URI is `bolt://localhost:7687`.

### 4. Set environment variables

Copy the example file and edit the values:

```powershell
Copy-Item .env.example .env
```

At minimum, configure:

```env
OPENAI_API_KEY=your-openai-api-key
LLM_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small

DATABASE_URL=postgresql+psycopg2://postgres:yourpassword@localhost:5432/research_db
CHROMA_PERSIST_DIR=./chroma_db
UPLOAD_DIR=./uploads

NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password
```

To enable scanned-PDF OCR, install Tesseract and set:

```env
PDF_OCR_ENABLED=true
PDF_OCR_LANGUAGE=eng
```

### 5. Start the Streamlit app

```powershell
streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501).

### 6. Start the API (optional)

In another terminal:

```powershell
uvicorn api.main:app --reload --port 8000
```

Open the interactive API docs at [http://localhost:8000/docs](http://localhost:8000/docs).

## Self-hosted Docker deployment

The Compose setup is intended for a **private, single-owner deployment** on a Linux server with Docker Compose v2. It puts Streamlit and FastAPI behind Caddy's HTTPS and Basic Auth gate. It is not multi-user authentication or per-user data isolation.

1. Point a DNS name you control (for example, `research.example.com`) at the server, and allow inbound TCP ports 80 and 443. Install Docker Engine and the Docker Compose plugin.
2. From the project directory, create and edit the environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

   Set `OPENAI_API_KEY`, `APP_DOMAIN`, `APP_USER`, and strong, unique `POSTGRES_PASSWORD` and `NEO4J_PASSWORD` values. Keep `NEO4J_USER=neo4j`. Use alphanumeric database passwords so they can be safely embedded in `DATABASE_URL` by Compose. Generate a Caddy password hash with:

   ```sh
   docker run --rm caddy:2-alpine caddy hash-password --plaintext 'choose-a-long-unique-password'
   ```

   Put the resulting hash in `APP_PASSWORD_HASH` in `.env`; quote it with single quotes because bcrypt hashes contain `$`. Do not use the example placeholder values or commit `.env`.
3. Start the stack and check its health:

   ```sh
   docker compose up -d --build
   docker compose ps
   docker compose logs --tail=100
   ```

   The one-shot `migrate` service must finish successfully before the API and UI start. Caddy obtains and renews the HTTPS certificate when the public DNS and firewall are configured correctly.
4. Open `https://<APP_DOMAIN>` and sign in with `APP_USER` and the password used to generate the hash. The API is available under `https://<APP_DOMAIN>/api`; interactive docs are at `/api/docs`.

Only Caddy publishes host ports. PostgreSQL, Neo4j, Redis, ChromaDB, the API, and Streamlit stay on the Compose network. Persistent named volumes hold database, graph, queue, vector, upload, and Caddy state. Back up **all** named volumes; a PostgreSQL dump alone does not include uploaded files, vectors, or graph data. Keep backups encrypted and test restores before relying on them.

This deployment runs one API/UI instance and one ingestion worker. Conversation memory is process-local, so do not scale the UI/API to multiple replicas without moving that memory to shared storage. For local development without Docker, follow the Python setup above instead.

## Using the application

### Import sources

Open **Upload** and choose one or more PDF, DOCX, or TXT files, or enter a public web page URL. The importer parses the content, creates chunks and embeddings, stores paper metadata, and updates the graph. DOI and URL duplicates are skipped by the Streamlit importer.

Public web imports are restricted to publicly reachable HTTP(S) pages on standard ports. Redirects are not followed, and pages larger than 5 MB are rejected. API file uploads support PDF, DOCX, and TXT files up to 25 MB.

### Ask questions

Use the **Chat** page to ask about one selected paper or your full library. Answers are grounded in retrieved passages; expand the evidence cards to inspect the text, paper, section, and page. Export the conversation as Markdown from the sidebar.

### Compare papers

Open **Compare**, select two to four papers, then choose paper comparison or literature review. Both workflows use numbered retrieved excerpts and can be downloaded as Markdown. The literature-review mode synthesizes themes, methods, findings, disagreements, limitations, and gaps; it is not an exhaustive review of each full paper. A warning appears if generated citations are missing or refer to unknown passages.

### Manage notes and the library

- Add and export paper annotations on **Annotations**.
- Search the **Library** by title, author, or abstract and filter by year.
- Export the visible library metadata as CSV.
- Browse paper and concept relationships on **Graph**.

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/papers/upload` | Upload a PDF, DOCX, or TXT document |
| `GET` | `/papers` | List papers; optional `year` and `author` filters |
| `GET` | `/papers/{paper_id}` | Get a paper by ID |
| `POST` | `/ask` | Ask a question; optionally pass `paper_id` and `conversation_id` |
| `GET` | `/health/live` | Check whether the API process is responding |
| `GET` | `/health/ready` | Check PostgreSQL, Neo4j, ChromaDB, and Redis connectivity |

## Tests

Run the focused offline tests:

```powershell
python -m unittest -v test_enhancements
```

The app also depends on configured OpenAI, PostgreSQL, Neo4j, and ChromaDB services for end-to-end operation.

## Limitations

- The application has no built-in user accounts or per-user data isolation. The Docker deployment adds a single shared Caddy Basic Auth gate; do not expose application ports directly or treat that gate as multi-user authentication.
- OCR requires Tesseract to be installed separately on the host.
- Citation numbers are checked against the retrieved excerpts, but claim-to-evidence entailment is not automatically proven.
- Public web imports handle HTML pages; they do not crawl sites or follow redirects.

## License

This project is distributed under the MIT License. See [LICENSE](LICENSE).

## Author

**Muberser Hossain**
