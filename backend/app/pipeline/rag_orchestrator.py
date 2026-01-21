# backend/app/pipeline/rag_orchestrator.py

import logging
from typing import List

from app.core.config import settings
from app.models.domain import DocumentChunk
from app.models.schemas import QueryDebugInfo, QueryRequest, QueryResponse, Source
from app.services.embeddings import EmbeddingService
from app.services.llm_client import LLMClient
from app.services.qdrant_client import QdrantService
from app.agents.relevance_agent import RelevanceAgent
from app.agents.generator_agent import GeneratorAgent
from app.agents.factcheck_agent import FactCheckAgent

logger = logging.getLogger(__name__)


class RagOrchestrator:
    def __init__(self) -> None:
        self.llm_client = LLMClient()
        self.embedder = EmbeddingService()
        self.qdrant = QdrantService()
        self.relevance_agent = RelevanceAgent(self.llm_client)
        self.generator_agent = GeneratorAgent(self.llm_client)
        self.factcheck_agent = FactCheckAgent(self.llm_client)

    @classmethod
    def dependency(cls) -> "RagOrchestrator":
        # Simple factory for FastAPI Depends
        return cls()

    async def run_query(self, payload: QueryRequest) -> QueryResponse:
        max_retries = payload.max_retries or settings.max_retries
        retries = 0

        retrieved_ids: List[str] = []
        filtered_ids: List[str] = []

        last_answer = ""
        last_score = 0.0
        last_sources: List[Source] = []

        while True:
            # 1) Embed query
            query_vec = await self.embedder.embed_query(payload.query)

            # 2) Retrieve candidate chunks
            top_k = settings.retrieval_top_k + retries * 5
            candidate_chunks = self.qdrant.search(query_vec, top_k=top_k)
            retrieved_ids = [c.id for c in candidate_chunks]

            if not candidate_chunks:
                logger.warning("No chunks retrieved from Qdrant")
                # graceful failure response
                return QueryResponse(
                    answer="No relevant documents found for this query in the current index.",
                    sources=[],
                    factual_score=0.0,
                    retries=retries,
                    debug_info=QueryDebugInfo(
                        retrieved_chunk_ids=retrieved_ids,
                        filtered_chunk_ids=[],
                    )
                    if payload.debug
                    else None,
                )

            # 3) Relevance Agent
            filtered_chunks = await self.relevance_agent.run(payload.query, candidate_chunks)
            filtered_ids = [c.id for c in filtered_chunks]

            # 4) Generator Agent
            answer, cited_ids = await self.generator_agent.run(payload.query, filtered_chunks)

            # 5) Fact-Check Agent
            fc_result = await self.factcheck_agent.run(payload.query, filtered_chunks, answer)

            sources = self._build_sources(filtered_chunks, cited_ids)
            last_answer = answer
            last_score = fc_result.factual_score
            last_sources = sources

            logger.info(
                "Pipeline attempt=%d factual_score=%.3f contradictions=%s",
                retries,
                fc_result.factual_score,
                fc_result.has_contradictions,
            )

            if fc_result.factual_score >= settings.factual_score_threshold and not fc_result.has_contradictions:
                debug_info = (
                    QueryDebugInfo(
                        retrieved_chunk_ids=retrieved_ids,
                        filtered_chunk_ids=filtered_ids,
                    )
                    if payload.debug
                    else None
                )
                return QueryResponse(
                    answer=answer,
                    sources=sources,
                    factual_score=fc_result.factual_score,
                    retries=retries,
                    debug_info=debug_info,
                )

            retries += 1
            if retries > max_retries:
                logger.warning("Max retries reached, returning last attempt with score=%.3f", last_score)
                debug_info = (
                    QueryDebugInfo(
                        retrieved_chunk_ids=retrieved_ids,
                        filtered_chunk_ids=filtered_ids,
                    )
                    if payload.debug
                    else None
                )
                return QueryResponse(
                    answer=last_answer,
                    sources=last_sources,
                    factual_score=last_score,
                    retries=retries,
                    debug_info=debug_info,
                )

    def _build_sources(self, chunks: List[DocumentChunk], cited_ids: List[str]) -> List[Source]:
        id_to_chunk = {c.id: c for c in chunks}
        sources: List[Source] = []
        for cid in cited_ids:
            c = id_to_chunk.get(cid)
            if not c:
                continue
            snippet = c.text[:300]
            sources.append(
                Source(
                    id=c.id,
                    document_id=c.document_id,
                    source=c.source,
                    snippet=snippet,
                )
            )
        return sources
