# backend/app/services/qdrant_client.py

import logging
from typing import List

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.core.config import settings
from app.models.domain import DocumentChunk

logger = logging.getLogger(__name__)


class QdrantService:
    def __init__(self) -> None:
         # If you use URL-based init in docker: url=settings.qdrant_url
        self.client = QdrantClient(url=settings.qdrant_url, timeout=settings.qdrant_timeout_seconds)
        self.collection_name = settings.qdrant_collection

    def ensure_collection(self, vector_size: int) -> None:
        """
        Create collection if it doesn't exist yet.
        Call this once before first upsert.
        """
        if self.client.collection_exists(self.collection_name):
            return

        logger.info("Creating Qdrant collection '%s' with vector size=%d", self.collection_name, vector_size)
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE,
            ),
        )

    def upsert_chunk(self, chunk: DocumentChunk, embedding: list[float]) -> None:
        """
        Upsert a single point (chunk) into Qdrant.
        """
        self.ensure_collection(vector_size=len(embedding))

        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                models.PointStruct(
                    id=chunk.id,
                    vector=embedding,
                    payload={
                        "document_id": chunk.document_id,
                        "text": chunk.text,
                        "source": chunk.source,
                        "metadata": chunk.metadata,
                    },
                )
            ],
            wait=True,
        )
        logger.info("Upserted chunk id=%s doc_id=%s text=%s", chunk.id, chunk.document_id, chunk.text)

    def search(self, query_embedding: list[float], top_k: int) -> List[DocumentChunk]:
        """
        Similarity search using the new Query API: query_points().
        """
        logger.info("Qdrant search: top_k=%d", top_k)

        try:
            result = self.client.query_points(
                collection_name=self.collection_name,
                query=query_embedding,
                limit=top_k,
                with_payload=True,
            )
        except UnexpectedResponse as e:
            msg = str(e)
            if "Not found: Collection" in msg:
                logger.warning(
                    "Qdrant collection '%s' not found, returning empty results.",
                    self.collection_name,
                )
                return []
            raise

        chunks: List[DocumentChunk] = []
        for point in result.points:
            payload = point.payload or {}
            chunks.append(
                DocumentChunk(
                    id=str(point.id),
                    document_id=str(payload.get("document_id", "")),
                    text=str(payload.get("text", "")),
                    source=str(payload.get("source", "")),
                    metadata=payload.get("metadata", {}) or {},
                )
            )

        return chunks
