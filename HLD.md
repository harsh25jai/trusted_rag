# Trusted RAG System – High Level Design (HLD)

## 1. Purpose

The Trusted RAG System is a Retrieval-Augmented Generation (RAG) pipeline designed to produce **fact-checked, low-hallucination answers**. It uses a **three-step agentic pipeline**:

1. **Relevance Agent** – filters retrieved context.
2. **Generator Agent** – generates answers with mandatory citations.
3. **Fact-Check Agent** – validates answers and enforces factual accuracy.

The system is:

- **LLM-agnostic** at the design level, but implemented with **Ollama + LLaMA 3.1 8B** in v1.
- Designed for **CPU-only** environments.
- Fully containerized with **Docker Compose**.

---

## 2. System Goals

### 2.1 Functional Goals

- Accept natural language queries via REST API and UI.
- Retrieve semantically relevant documents from a vector database.
- Apply a three-step RAG pipeline with:
  - Relevance filtering
  - Grounded generation with citations
  - Fact-checking and scoring
- Optionally retry when factual score is low or contradictions are detected.
- Provide a simple UI for interactive querying.
- Support synchronous and asynchronous ingestion of documents.

### 2.2 Non-Functional Goals

- **Trust & Reliability** – reduce hallucinations, ensure grounding in documents.
- **Modularity** – components (LLM, DB, UI) can be swapped with minimal changes.
- **Deployability** – all services run under Docker Compose.
- **Observability** – clear logging and debuggable pipeline behavior.
- **Scalability (lightweight)** – within CPU-only constraints.

---

## 3. High-Level Architecture

### 3.1 Components

- **Backend Service (FastAPI)**  
  - Exposes REST APIs:
    - `/api/query`
    - `/api/ingest`
    - `/api/health`
  - Orchestrates the three-step RAG pipeline.
  - Communicates with Qdrant, Ollama, and Redis.

- **UI Service (Streamlit)**  
  - Simple front-end for:
    - Entering queries
    - Viewing answers, sources, scores
    - Optional debug information

- **Worker Service (Redis-based)**  
  - Consumes ingestion jobs from Redis.
  - Performs background ingestion:
    - Embedding
    - Upserting into Qdrant

- **Qdrant**  
  - Vector database for storing document embeddings and metadata.
  - Provides similarity search for retrieval.

- **Ollama**  
  - Local LLM server hosting models:
    - LLaMA 3.1 8B (generation + reasoning)
    - Embedding model (e.g., all-MiniLM-L6-v2)

- **Redis**  
  - Message queue for background ingestion jobs.

---

### 3.2 Context Diagram (Textual)

```text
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
            +---+------+---+---+
                |      |   |
                |      |   |
       Vector DB|      |   | LLM Server
    +-----------v-+    |  +-v-------------+
    |   Qdrant     |   |  |   Ollama     |
    | (embeddings) |   |  | (LLaMA 3.1)  |
    +------------- +   |  +--------------+
                       |
                       |  Async Jobs
                 +-----v------+
                 |  Worker    | (Redis queue)
                 +------------+
                     ^
                     |
                 +---+---+
                 | Redis |
                 +-------+
```

---

## 4. Data Flow Overview

### 4.1 Query Flow (Synchronous)

1. User submits query via UI (`/api/query` under the hood) or direct API.
2. Backend:
   - Embeds query via Ollama embedding model.
   - Queries Qdrant for `top_k` similar chunks.
3. **Relevance Agent** filters candidate chunks → `filtered_chunks`.
4. **Generator Agent** creates an answer using only `filtered_chunks`, with inline citations like `[chunk-id]`.
5. **Fact-Check Agent**:
   - Splits answer into sentences.
   - Classifies each as `supported`, `unsupported`, or `contradicted`.
   - Computes a factual score (0–1) and `has_contradictions` flag.
6. Orchestrator:
   - If score ≥ threshold and no contradictions → returns answer.
   - Otherwise:
     - Optionally retries with broader retrieval (higher `top_k`).
     - Uses `max_retries` to cap retries.
7. Response returned to UI or API client:
   - Answer text
   - Sources
   - Factual score
   - Number of retries
   - Optional debug info (retrieved vs filtered chunk IDs).

### 4.2 Ingestion Flow (Sync & Async)

1. Client calls `/api/ingest` with:
   - `document_id`
   - `text`
   - `source`
   - `metadata`
   - `async_mode` flag
2. If `async_mode = false`:
   - Backend:
     - Embeds the text.
     - Upserts into Qdrant as a `DocumentChunk`.
3. If `async_mode = true`:
   - Backend pushes a job into Redis queue `ingestion_jobs`.
   - Worker:
     - Pulls jobs from Redis.
     - Embeds text via Ollama.
     - Upserts into Qdrant.

---

## 5. Component Responsibilities

### 5.1 Backend (FastAPI)

- Provide public HTTP API.
- Coordinate RAG pipeline:
  - Manage retrieval, relevance filtering, generation, fact-checking.
  - Implement retry logic based on factual score.
- Abstract Qdrant and LLM through service classes.
- Implement ingestion endpoints (sync + async).

### 5.2 UI (Streamlit)

- Basic text input + results view:
  - Query box
  - Answer text
  - Factual score
  - Sources
- Debug toggle:
  - Retrieved chunk IDs
  - Filtered chunk IDs

### 5.3 Worker

- Offload ingestion to avoid blocking API.
- Use same code paths for embedding and Qdrant upsert as backend.

### 5.4 Qdrant

- Store document chunks as vector points:
  - `id`
  - `vector`
  - Payload: `document_id`, `text`, `source`, `metadata`.
- Serve similarity search for queries.

### 5.5 Ollama

- Provide LLM for:
  - Relevance classification
  - Answer generation with citations
  - Fact-check reasoning
  - Embeddings

---

## 6. Deployment View

The system is deployed via `docker-compose.yml` with services:

- `backend` (FastAPI)
- `ui` (Streamlit)
- `worker` (Redis worker)
- `qdrant`
- `ollama`
- `redis`

Each service has:

- A dedicated Dockerfile.
- Configurable env vars (e.g., `QDRANT_URL`, `LLM_BASE_URL`, `FACTUAL_SCORE_THRESHOLD`).

Traffic flow:

- External clients → `ui` / `backend`
- Internal network:
  - `backend` ↔ `qdrant`
  - `backend` ↔ `ollama`
  - `backend` ↔ `redis`
  - `worker` ↔ `redis`
  - `worker` ↔ `qdrant`
  - `worker` ↔ `ollama`

---

## 7. RAG Pipeline Overview (Conceptual)

The RAG pipeline behaves like a guarded state machine:

```text
[USER QUERY]
     |
     v
 [RETRIEVE] --> [CANDIDATE CHUNKS]
     |
     v
[RELEVANCE AGENT] --> [FILTERED CHUNKS]
     |
     v
[GENERATOR AGENT] --> [DRAFT ANSWER + CITATIONS]
     |
     v
[FACT-CHECK AGENT] --> [FACTUAL SCORE, CONTRADICTIONS?]
     |
     +--> if score ok & no contradictions --> [FINAL ANSWER]
     |
     +--> else --> [RETRY with expanded retrieval] (until max_retries)
```

Key properties:

- Pipeline is **self-correcting**.
- Answers are **never returned unchecked**.
- **Trust threshold** is configurable via env.

---

## 8. Extensibility

Future extensions can include:

- Adding more agents (e.g., Style Agent, Safety Agent).
- Swapping LLM providers (OpenAI/Anthropic) via `LLMClient`.
- Adding file-based ingestion (PDF parsing, etc.).
- Domain-specific retrieval filters (metadata-based).

---

This HLD describes what the Trusted RAG System does, how components interact, and how data flows through the three-step pipeline. Low Level Design (LLD) further refines this into concrete classes, methods, and prompt contracts.
