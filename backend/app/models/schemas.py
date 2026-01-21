# backend/app/models/schemas.py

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
