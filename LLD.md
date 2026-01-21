# Trusted RAG System – Low Level Design (LLD)

This document specifies the **Low Level Design** for the Trusted RAG System.  
It covers concrete modules, classes, function signatures, and prompt contracts for the agents.

> Note: This is an internal engineering document and is separate from the user-facing README.

---

## 1. Technologies & Assumptions

- **Language:** Python 3.10+
- **Backend:** FastAPI (async)
- **UI:** Streamlit
- **Vector DB:** Qdrant
- **LLM Server:** Ollama (LLaMA 3.1 8B + embedding model)
- **Queue:** Redis
- **Deployment:** Docker Compose (CPU-only)

---

## 2. Backend Code Structure

```text
backend/
└─ app/
   ├─ main.py
   ├─ api/
   │  ├─ routes_query.py
   │  ├─ routes_ingest.py
   │  └─ routes_health.py
   ├─ core/
   │  ├─ config.py
   │  └─ logging.py
   ├─ models/
   │  ├─ domain.py
   │  └─ schemas.py
   ├─ services/
   │  ├─ llm_client.py
   │  ├─ qdrant_client.py
   │  ├─ embeddings.py
   │  └─ ingestion.py
   ├─ agents/
   │  ├─ relevance_agent.py
   │  ├─ generator_agent.py
   │  └─ factcheck_agent.py
   └─ pipeline/
      └─ rag_orchestrator.py
```

---

## 3. Core Configuration & Logging

### 3.1 `core/config.py`

- Defines environment-driven settings via Pydantic_Settings `BaseSettings`.

Key fields:

- `qdrant_url: str`
- `qdrant_collection: str`
- `llm_base_url: str`
- `llm_model_name: str`
- `embedding_model_name: str`
- `retrieval_top_k: int`
- `factual_score_threshold: float`
- `max_retries: int`

### 3.2 `core/logging.py`

- Configures root logger with stdout handler, ISO timestamps, and log level (INFO/DEBUG).

---

## 4. Models

### 4.1 Domain Models – `models/domain.py`

```python
from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class DocumentChunk:
    id: str
    document_id: str
    text: str
    source: str
    metadata: Dict[str, Any]


@dataclass
class AnswerSentenceCheck:
    sentence: str
    status: str  # "supported" | "unsupported" | "contradicted"
    supporting_sources: List[str]


@dataclass
class FactCheckResult:
    factual_score: float
    sentence_checks: List[AnswerSentenceCheck]
    has_contradictions: bool
```

### 4.2 API Schemas – `models/schemas.py`

```python
from typing import List, Optional
from pydantic import BaseModel


class Source(BaseModel):
    id: str
    document_id: str
    source: str
    snippet: str


class QueryRequest(BaseModel):
    query: str
    max_retries: Optional[int] = None
    debug: bool = False


class QueryDebugInfo(BaseModel):
    retrieved_chunk_ids: List[str]
    filtered_chunk_ids: List[str]


class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    factual_score: float
    retries: int
    debug_info: Optional[QueryDebugInfo] = None


class IngestRequest(BaseModel):
    document_id: str
    text: str
    source: str
    metadata: Optional[dict] = None
    async_mode: bool = False
```

---

## 5. Services

### 5.1 LLMClient – `services/llm_client.py`

**Responsibilities:**

- Wrap Ollama HTTP API.
- Provide:
  - `generate(prompt: str, temperature: float) -> str`
  - `embed(text: str) -> list[float]`

**Key Methods:**

```python
class LLMClient:
    async def generate(self, prompt: str, temperature: float = 0.1) -> str: ...
    async def embed(self, text: str) -> list[float]: ...
```

### 5.2 EmbeddingService – `services/embeddings.py`

```python
class EmbeddingService:
    def __init__(self, llm_client: LLMClient) -> None: ...
    async def embed_query(self, query: str) -> list[float]: ...
    async def embed_chunk(self, text: str) -> list[float]: ...
```

### 5.3 QdrantService – `services/qdrant_client.py`

**Responsibilities:**

- Abstract Qdrant operations:
  - `search(query_embedding, top_k) -> List[DocumentChunk]`
  - `upsert_chunk(chunk: DocumentChunk, embedding: List[float])`

### 5.4 IngestionService – `services/ingestion.py`

**Responsibilities:**

- MVP: ingest plain text as a single chunk.
- Future: implement chunking logic here.

```python
class IngestionService:
    async def ingest_plain_text(
        self, document_id: str, text: str, source: str, metadata: Dict | None = None
    ) -> None:
        ...
```

---

## 6. API Layer

### 6.1 `api/routes_query.py`

```python
@router.post("/query", response_model=QueryResponse)
async def query_endpoint(
    payload: QueryRequest,
    orchestrator: RagOrchestrator = Depends(RagOrchestrator.dependency),
) -> QueryResponse:
    return await orchestrator.run_query(payload)
```

### 6.2 `api/routes_ingest.py`

- Supports:
  - Synchronous ingestion (`async_mode = false`)
  - Async ingestion (enqueue job in Redis when `async_mode = true`)

### 6.3 `api/routes_health.py`

- Returns `{"status": "ok"}` for health checks.

---

## 7. Agents

Agents are stateless classes under `app/agents/`.  
Each has a `run(...)` method and an associated **prompt contract**.

### 7.1 RelevanceAgent – `agents/relevance_agent.py`

**Role:** Select relevant chunks from the retrieved set.

**Interface:**

```python
class RelevanceAgent:
    async def run(self, query: str, chunks: List[DocumentChunk]) -> List[DocumentChunk]:
        ...
```

**Internal Steps:**

1. Build `chunks_block`:

   ```text
   [chunk-id]
   {text}

   [chunk-id-2]
   {text}
   ```

2. Build prompt with:
   - Query
   - Rules:
     - Define relevance
     - Prefer 5–10 chunks
     - Output JSON with `relevant_ids`.
3. Call `LLMClient.generate`.
4. Parse JSON:

   ```json
   {"relevant_ids": ["chunk-1", "chunk-3"]}
   ```

5. Filter original `chunks` by ID.

**Prompt Contract (summary):**

- Output must be:

  ```json
  {
    "relevant_ids": ["chunk-1", "chunk-3"]
  }
  ```

- No text outside JSON.

---

### 7.2 GeneratorAgent – `agents/generator_agent.py`

**Role:** Generate answer from filtered chunks with mandatory citations.

**Interface:**

```python
class GeneratorAgent:
    async def run(
        self,
        query: str,
        chunks: List[DocumentChunk],
    ) -> Tuple[str, List[str]]:
        ...
```

**Outputs:**

- `answer: str` – natural language answer.
- `used_chunk_ids: List[str]` – extracted from citations.

**Behavior:**

1. Build `chunks_block` (same format as RelevanceAgent).
2. Prompt rules:
   - Use only provided chunks.
   - Every factual statement must have `[chunk-id]` citation.
   - If context insufficient, explicitly say so.
3. Call `LLMClient.generate`.
4. Extract cited IDs with regex `\[([^\]]+)\]`.
5. Ensure IDs exist in provided chunks.

**Prompt Contract (summary):**

- Output: plain text with citations like `[chunk-id]`.
- No JSON required.

---

### 7.3 FactCheckAgent – `agents/factcheck_agent.py`

**Role:** Sentence-level fact-checking of the generated answer.

**Interface:**

```python
class FactCheckAgent:
    async def run(
        self,
        query: str,
        chunks: List[DocumentChunk],
        answer: str,
    ) -> FactCheckResult:
        ...
```

**Behavior:**

1. Build `chunks_block`.
2. Prompt instructions:
   - Split answer into sentences.
   - For each sentence:
     - Label: `supported`, `unsupported`, or `contradicted`.
     - Provide `sources` (chunk IDs) if supported or contradicted.
   - Compute:
     - `factual_score` (0–1).
     - `has_contradictions: bool`.
   - Return **only JSON** with schema:

   ```json
   {
     "factual_score": 0.92,
     "has_contradictions": false,
     "sentence_checks": [
       {
         "sentence": "Text",
         "status": "supported",
         "sources": ["chunk-1"]
       }
     ]
   }
   ```

3. Parse JSON into `FactCheckResult`.
4. On parsing error:
   - Log and return pessimistic `FactCheckResult` with score `0.0` and `has_contradictions = True`.

---

## 8. Orchestrator

### 8.1 RagOrchestrator – `pipeline/rag_orchestrator.py`

**Responsibilities:**

- Glue services and agents into a single pipeline.
- Handle errors and retries.

**Interface:**

```python
class RagOrchestrator:
    @classmethod
    def dependency(cls) -> "RagOrchestrator": ...
    async def run_query(self, payload: QueryRequest) -> QueryResponse: ...
```

**Algorithm (simplified):**

1. Determine `max_retries` (from payload or settings).
2. Initialize `retries = 0`.
3. Loop:
   - Embed query → `query_vec`.
   - Retrieve candidate chunks from Qdrant.
   - If no chunks:
     - Return “No relevant documents” response with score `0.0`.
   - Run `RelevanceAgent` → `filtered_chunks`.
   - Run `GeneratorAgent` → `answer`, `cited_ids`.
   - Run `FactCheckAgent` → `FactCheckResult`.
   - If `factual_score >= threshold` and no contradictions:
     - Build `Source` list from `filtered_chunks` and `cited_ids`.
     - Return successful `QueryResponse`.
   - Else:
     - Increment `retries`.
     - If `retries > max_retries`:
       - Return last attempt (even if low score).

---

## 9. UI (Streamlit)

### 9.1 `ui/streamlit_app.py`

**Key elements:**

- Sidebar:
  - Backend URL input
  - Debug toggle
- Main:
  - Query text area
  - Button: “Run Trusted RAG”
  - Display:
    - Answer
    - Factual score
    - Retries
    - Sources (ID + snippet)
    - Debug info (retrieved vs filtered IDs) if enabled

Calls backend:

- POST `/api/query` with `{ "query": ..., "debug": true/false }`.

---

## 10. Worker & Redis

### 10.1 `worker/redis_worker.py`

**Behavior:**

1. Connect to Redis (`REDIS_HOST`, `REDIS_PORT`, `INGESTION_QUEUE_NAME`).
2. `BLPOP` on queue `ingestion_jobs`.
3. For each job:
   - Parse JSON:
     - `document_id`, `text`, `source`, `metadata`.
   - Instantiate:
     - `LLMClient`
     - `EmbeddingService`
     - `QdrantService`
     - `IngestionService`
   - Call `ingestion.ingest_plain_text(...)`.

---

## 11. Error Handling

- **LLM timeouts / HTTP errors**
  - Catch exceptions in `LLMClient` callers.
  - Return safe messages or low factual scores.

- **Qdrant failures**
  - Log error; return empty retrieval result.
  - Orchestrator returns “No relevant documents” message.

- **JSON parsing errors (agents)**
  - RelevanceAgent:
    - Fallback: keep all chunks.
  - FactCheckAgent:
    - Fallback: `FactCheckResult(factual_score=0.0, has_contradictions=True)`.

---

## 12. Testing Strategy

- Unit tests:
  - `RelevanceAgent` with dummy LLM.
  - `GeneratorAgent` citation extraction.
  - `FactCheckAgent` JSON parsing.
- Integration tests:
  - `RagOrchestrator` with mocked Qdrant and LLM.
- Future:
  - End-to-end tests using test documents and real LLM calls (optional/manual).

---

This LLD defines the concrete implementation details for the Trusted RAG System: classes, method signatures, data models, and prompt contracts. It is meant to guide development and ensure consistency across services and agents.
