# Trusted RAG System

A reliable Retrieval-Augmented Generation (RAG) pipeline with multi-step verification to ensure factual correctness of AI-generated responses. Designed for CPU-only machines and easily deployable with Docker Compose.

---

## Table of Contents
- Overview  
- Architecture  
- Folder Structure  
- Requirements  
- Setup  
- Running the System  
- Using the System  
- Pipeline Description  
- Troubleshooting  
- License  
- Developer Guide (Architecture & Implementation)  
- Ingestion Examples  
- Testing  

---

## Overview

Trusted RAG implements a three-step self-correcting pipeline:

### **1. Relevance Agent**
Filters retrieved documents and removes irrelevant or noisy content.

### **2. Generator Agent**
Generates answers based only on filtered chunks, with mandatory source citations.

### **3. Fact-Check Agent**
Validates every generated sentence, calculates factual score, detects contradictions, and triggers retries.

This dramatically reduces hallucinations and ensures answers remain grounded.

---

## Architecture

### Components
- **Backend (FastAPI)** — Hosts APIs and executes RAG pipeline  
- **UI (Streamlit)** — Interactive UI  
- **Worker (Redis Queue)** — Async ingestion processing  
- **Qdrant** — Vector DB  
- **Ollama** — Local LLM server (LLaMA 3.1 8B)

All deployed via Docker Compose for easy and consistent setup.

---

## Folder Structure

```text
trusted_rag/
# FastAPI + RAG pipeline
├─ backend/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ app/               # FastAPI + RAG pipeline
│     ├─ main.py
│     ├─ api/
│     │  ├─ routes_query.py      # /api/query
│     │  ├─ routes_ingest.py     # /api/ingest
│     │  └─ routes_health.py     # /api/health
│     ├─ core/
│     │  ├─ config.py            # Settings & environment variables
│     │  └─ logging.py           # Logging setup
│     ├─ models/
│     │  ├─ domain.py            # Internal domain models
│     │  └─ schemas.py           # Pydantic API schemas
│     ├─ services/
│     │  ├─ llm_client.py        # Ollama client
│     │  ├─ qdrant_client.py     # Qdrant wrapper
│     │  ├─ embeddings.py        # Embedding helper
│     │  └─ ingestion.py         # Simple text ingestion (chunk + embed + upsert)
│     ├─ agents/
│     │  ├─ relevance_agent.py   # Filters retrieved chunks
│     │  ├─ generator_agent.py   # Generates cited answers
│     │  └─ factcheck_agent.py   # Fact-checks answers
│     └─ pipeline/
│        └─ rag_orchestrator.py  # Orchestrates the 3-step pipeline + retries
├─ ui/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ streamlit_app.py
├─ worker/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ redis_worker.py
├─ docker-compose.yml
├─ README.md
```
---

## Requirements

### Software
- Docker ≥ 24  
- Docker Compose ≥ 2.20  
- CPU-only machine supported. No GPU required.
- Stable internet (for pulling models and images)

### For development (optional):
- Python 3.10+
- pip, venv, pytest for local testing

### Hardware
- CPU-only supported  
- LLaMA 3.1 8B model requires ~6–8GB RAM available

---

## Setup

### 1. Clone Repository
```bash
git clone <repo_url>
cd trusted_rag
```

### 2. (Optional) Create a .env file
```env
QDRANT_URL=http://qdrant:6333
QDRANT_COLLECTION=documents
LLM_BASE_URL=http://ollama:11434
LLM_MODEL_NAME=llama3.2:1b
EMBEDDING_MODEL_NAME=all-MiniLM-L6-v2
RETRIEVAL_TOP_K=10
FACTUAL_SCORE_THRESHOLD=0.8
MAX_RETRIES=1
```

### 3. Build Docker Images
```bash
docker-compose build
```

### 4. Initialize Ollama (first run) TODO: Add this as automated by docker for run check, running docker-compose up with ollama like docker exec -it trusted_rag_ollama bash | ollama list | ollama pull llama3.2:1b
```bash
docker run -it -v ollama_data:/root/.ollama ollama/ollama:latest
ollama pull llama3.2:1b
```
---

## Running test
```bash
docker exec -it trusted_rag_backend python /app/scripts/smoke_test.py
```

## Running the System

### Start All Services
```bash
docker-compose up
```

### Access URLs
| Service | URL |
|--------|------|
| Backend API | http://localhost:8000 |
| UI (Streamlit) | http://localhost:8501 |
| Qdrant DB | http://localhost:6333 |
| Ollama LLM | http://localhost:11434 |
| worker | background ingestion worker |
| redis | queue for ingestion jobs |

### Stop Services
```bash
docker-compose down
```

---

## Using the System

### **UI Workflow**
1. Open `http://localhost:8501`
2. Enter query
3. Enable *debug* toggle (optional)
4. Run Trusted RAG

### **Backend Workflow**

#### Sync Ingestion
```bash
curl -X POST http://localhost:8000/api/ingest   -H "Content-Type: application/json"   -d '{
    "document_id": "doc-1",
    "text": "This is a sample trusted RAG document explaining the pipeline.",
    "source": "manual",
    "metadata": {"type": "demo"},
    "async_mode": false
  }'

```

#### Async Ingestion (Redis Worker)
```bash
curl -X POST http://localhost:8000/api/ingest   -H "Content-Type: application/json"   -d '{
    "document_id": "doc-2",
    "text": "Another document that will be ingested by the background worker.",
    "source": "manual",
    "metadata": {"type": "demo"},
    "async_mode": true
  }'
```

#### Query the System
```bash
curl -X POST http://localhost:8000/api/query   -H "Content-Type: application/json"   -d '{"query":"What is Trusted RAG?","debug":true}'
```

---

## Pipeline Description
The system uses a three-step RAG pipeline where each step has a clear responsibility:

### **Step 1 — Relevance Agent**
- Receives raw retrieved chunks  
- Filters out irrelevant ones  
- Keeps ~5–10 relevant chunks  
- Output: `relevant_chunks[]`

- #### More Detailed:
- Takes the retrieved documents and filters out anything that isn’t actually useful.
- This reduces noise and prevents the generator from using irrelevant text.
- Output: a smaller, cleaner set of context chunks.

### **Step 2 — Generator Agent**
- Generates answer using ONLY relevant chunks  
- Every factual line must include citations  
- If insufficient context → must explicitly say so  
- Output: `answer`, `used_chunk_ids[]`

- #### More Detailed:
- Uses only the filtered chunks to generate an answer.
- Every factual line must include a source citation (e.g. [chunk-1]).
- If the context doesn’t have enough information, it explicitly says so (no guessing).

### **Step 3 — Fact-Check Agent**
- Splits answer into sentences  
- Labels each sentence:
  - supported  
  - unsupported  
  - contradicted  
- Assigns factual score (0–1)  
- Detects contradictions  
- If below threshold → system retries  

- #### More Detailed:
- Reviews the generated answer sentence by sentence.
- Verifies whether each claim is supported, missing, or contradicted by the provided chunks.
- Calculates a factual score (0 to 1).
- If the score is too low or contradictions exist, the system retries with expanded retrieval or re-generation.

### **Outcomes**
- Reduced hallucinations  
- Self-correcting RAG flow  
- Domain-agnostic architecture  

- #### More Detailed:
- A measurable drop in hallucinations.
- A pipeline that doesn’t release answers unless they’re grounded in the actual documents.
- A reusable architecture we can apply to any domain (support, search, retail, internal knowledge base).
- A demo we can show internally as our “trusted RAG” foundation.

---

## Troubleshooting

### **Qdrant fails to start**
- Ensure port **6333** is free  
- Delete local volume if corrupted:
```bash
docker volume rm trusted_rag_qdrant_data
```

### **Ollama unhealthy**
- Exec into container:
```bash
docker exec -it trusted_rag_ollama bash
ollama list
```
- Pull model if missing.

### **Backend errors**
- Check logs:
```bash
docker logs trusted_rag_backend
```

### **Worker not consuming jobs**
- Ensure Redis is running  
- Check worker logs:
```bash
docker logs trusted_rag_worker
```

---

## License
MIT License — Free for internal and educational use.

---

## Developer Guide
This section is for developers extending or modifying the system.
### High-Level Architecture
```test
           +-------------------+
           |      User         |
           | (Browser / UI)    |
           +---------+---------+
                     |
                     v
             +-------+--------+
             |   UI Service   |  (Streamlit)
             +-------+--------+
                     |
                     v  HTTP (REST)
            +--------+---------+
            |   Backend API    |  (FastAPI)
            |  RAG Orchestrator|
            +---+----+----+----+
                |    |    |
                |    |    |
     Vector DB  |    |    |  LLM Server
    +-----------v-+  |  +-v-------------+
    |   Qdrant     |  |  |   Ollama     |
    | (embeddings) |  |  |  (LLaMA 3.1) |
    +------------- +  |  +--------------+
                      |
                      |  Async Jobs
                +-----v------+
                |  Worker    | (Redis queue)
                +------------+

```

```text
Embed Query
↓
Retrieve Chunks → Relevance Agent → Filtered Chunks
↓
Generator Agent → Answer + Citations
↓
Fact-Check Agent → Factual Score + Sentence Checks
↓
Retry? → Yes → Expand Retrieval
↓
Return Final Answer
```

---

### Backend Overview

Backend built with:
- FastAPI  
- Async-first architecture  
- Modularized RAG pipeline  
- Agents with strict prompt contracts  
- Typed domain models  

### RAG Orchestrator Flow
1. **Embed query via EmbeddingService** (Ollama embeddings).
2. **Retrieve candidate chunks from Qdrant** (retrieval_top_k).
3. **Relevance Agent** filters the chunks → `filtered_chunks`.
4. **Generator Agent** creates an answer using only `filtered_chunks`, with citations.
5. **Fact-Check Agent** scores the answer and checks for contradictions.
6. If:
- `factual_score >= threshold` and
- `has_contradictions == false`
   → Return answer.
7. Otherwise, retry with broader retrieval (up to `MAX_RETRIES`), or return the last attempt with its factual score.

---

### Agents at a Glance

- ### RelevanceAgent
    - **Input**: `query`, `candidate_chunks`
    - **Output**: `filtered_chunks`
    - **Description**: Uses an LLM prompt to return `{"relevant_ids": [...]}`.

- ### GeneratorAgent
    - **Input**: `query`, `filtered_chunks`
    - **Output**: `answer`, `used_chunk_ids`
    - **Description**: Ensures every factual statement has a `[chunk-id]` citation.

- ### FactCheckAgent
    - **Input**: `query`, `filtered_chunks`, `answer`
    - **Output**: `FactCheckResult` with `factual_score`, `sentence_checks`, `has_contradictions`.

---

### Running with Docker Compose
Quick reference:

```bash
# Build images
docker-compose build

# Start everything in foreground
docker-compose up

# Start in background
docker-compose up -d

# View logs
docker logs trusted_rag_backend
docker logs trusted_rag_worker
docker logs trusted_rag_ui

# Stop and remove containers (keep volumes)
docker-compose down
```

---

### Worker

- Redis queue: `ingestion_jobs`
- Background ingestion for large batches
- Uses same embedding + Qdrant services as backend

---

## Ingestion Examples

Bulk ingestion can be scripted as:

```python
import requests

docs = [
  {"document_id": "d1", "text": "...", "source":"manual"},
  {"document_id": "d2", "text": "...", "source":"pdf"},
]

for doc in docs:
    requests.post("http://localhost:8000/api/ingest", json=doc)
```

---

## Testing

### Run tests locally
```bash
pip install -r backend/requirements.txt pytest
pytest
```

Test structure includes:
- `test_relevance_agent.py`
- `test_rag_orchestrator.py`

---

This README provides a full quickstart guide, architecture overview, and developer documentation for the Trusted RAG system.
