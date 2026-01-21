# backend/app/services/embeddings.py

import logging
import asyncio
from typing import List

from sentence_transformers import SentenceTransformer

from app.core.config import settings

logger = logging.getLogger(__name__)
# Global singleton model per process
_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.embedding_model_name)
    return _model


class EmbeddingService:
    """
    v2: Embeddings are computed locally using sentence-transformers,
    not via Ollama's /api/embeddings.
    """

    def __init__(self) -> None:
        # nothing to do; model is handled as a module-level singleton
        pass

    async def _encode(self, text: str) -> List[float]:
        """
        Encode text into a vector using sentence-transformers.

        Uses asyncio.to_thread to avoid blocking the event loop,
        since model.encode is CPU-bound and synchronous.
        """
        model = _get_model()
        print('model model _encode', model)
        logger.debug("_encode model=%s", model)
        # normalize_embeddings=True gives better cosine similarity behavior
        emb = await asyncio.to_thread(
            model.encode,
            text,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return emb.tolist()

    async def embed_query(self, query: str) -> List[float]:
        return await self._encode(query)

    async def embed_chunk(self, text: str) -> List[float]:
        return await self._encode(text)

