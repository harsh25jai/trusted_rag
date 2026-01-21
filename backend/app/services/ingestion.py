# backend/app/services/ingestion.py

import uuid
from typing import Dict

from app.models.domain import DocumentChunk
from app.services.embeddings import EmbeddingService
from app.services.qdrant_client import QdrantService


class IngestionService:
    def __init__(self, embedder: EmbeddingService, qdrant: QdrantService) -> None:
        self.embedder = embedder
        self.qdrant = qdrant

    async def ingest_plain_text(
        self,
        document_id: str,
        text: str,
        source: str,
        metadata: Dict | None = None,
    ) -> None:
        """
        MVP: no chunking yet, treat full text as one chunk.
        Later we can add proper chunking logic here.
        """
        chunk_id = str(uuid.uuid4())
        chunk = DocumentChunk(
            id=chunk_id,
            document_id=document_id,
            text=text,
            source=source,
            metadata=metadata or {},
        )
        embedding = await self.embedder.embed_chunk(text)
        self.qdrant.upsert_chunk(chunk, embedding)
