# tests/test_relevance_agent.py

import asyncio
from typing import List

from app.agents.relevance_agent import RelevanceAgent
from app.models.domain import DocumentChunk


class DummyLLM:
    async def generate(self, prompt: str, temperature: float = 0.0) -> str:
        # Always pick first chunk as relevant
        return '{"relevant_ids": ["chunk-1"]}'


def test_relevance_agent_filters_chunks():
    llm = DummyLLM()
    agent = RelevanceAgent(llm_client=llm)  # type: ignore[arg-type]

    chunks: List[DocumentChunk] = [
        DocumentChunk(id="chunk-1", document_id="doc1", text="foo", source="s1", metadata={}),
        DocumentChunk(id="chunk-2", document_id="doc1", text="bar", source="s1", metadata={}),
    ]

    result = asyncio.run(agent.run("test query", chunks))
    assert len(result) == 1
    assert result[0].id == "chunk-1"
