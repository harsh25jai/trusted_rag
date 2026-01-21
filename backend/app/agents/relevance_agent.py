# backend/app/agents/relevance_agent.py

import json
import logging
from typing import List

from app.models.domain import DocumentChunk
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


class RelevanceAgent:
    def __init__(self, llm_client: LLMClient) -> None:
        self.llm = llm_client

    async def run(self, query: str, chunks: List[DocumentChunk]) -> List[DocumentChunk]:
        if not chunks:
            return []

        chunks_block = self._build_chunks_block(chunks)
        prompt = self._build_prompt(query, chunks_block)
        raw_output = await self.llm.generate(prompt, temperature=0.0)

        relevant_ids = self._parse_output(raw_output)
        if not relevant_ids:
            logger.warning("RelevanceAgent returned no relevant_ids, keeping all chunks as fallback")
            return chunks

        filtered = [c for c in chunks if c.id in relevant_ids]
        return filtered

    def _build_chunks_block(self, chunks: List[DocumentChunk]) -> str:
        parts: List[str] = []
        for c in chunks:
            parts.append(f"[{c.id}]\n{c.text}\n")
        return "\n".join(parts)

    def _build_prompt(self, query: str, chunks_block: str) -> str:
        return f"""
You are the Relevance Agent in a Retrieval-Augmented Generation (RAG) system.

Your job:
- You will receive a user query.
- You will receive a list of document chunks, each with a unique ID like [chunk-1], [chunk-2], etc.
- Your goal is to select ONLY the chunks that provide factual information directly useful for answering the query.

Rules:
- A chunk is RELEVANT if it contains information that could directly help answer the query.
- A chunk is IRRELEVANT if it is off-topic, generic, or only weakly related.
- Prefer to keep between 5 and 10 chunks if that many are clearly relevant.
- Use ONLY the chunk IDs that are provided.
- Do NOT use any external knowledge. Judge only from the query and the chunk texts.
- You MUST output a single JSON object only.
- Do NOT include any explanation, commentary, or text outside the JSON.

JSON format (schema):
{{
  "relevant_ids": ["chunk-1", "chunk-3"]
}}

User query:
---
{query}
---

Document chunks:
---
{chunks_block}
---

Now return ONLY the JSON object with the "relevant_ids" field.
""".strip()

    def _parse_output(self, text: str) -> List[str]:
        try:
            data = json.loads(text)
            ids = data.get("relevant_ids", [])
            if not isinstance(ids, list):
                return []
            return [str(x) for x in ids]
        except json.JSONDecodeError:
            logger.error("Failed to parse RelevanceAgent output as JSON: %s", text[:500])
            return []
