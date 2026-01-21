# backend/app/agents/generator_agent.py

import logging
import re
from typing import List, Tuple

from app.models.domain import DocumentChunk
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

CITATION_PATTERN = re.compile(r"\[([^\]]+)\]")


class GeneratorAgent:
    def __init__(self, llm_client: LLMClient) -> None:
        self.llm = llm_client

    async def run(self, query: str, chunks: List[DocumentChunk]) -> Tuple[str, List[str]]:
        chunks_block = self._build_chunks_block(chunks)
        prompt = self._build_prompt(query, chunks_block)
        answer = await self.llm.generate(prompt, temperature=0.2)
        used_ids = self._extract_cited_ids(answer, chunks)
        return answer, used_ids

    def _build_chunks_block(self, chunks: List[DocumentChunk]) -> str:
        parts: List[str] = []
        for c in chunks:
            parts.append(f"[{c.id}]\n{c.text}\n")
        return "\n".join(parts)

    def _build_prompt(self, query: str, chunks_block: str) -> str:
        return f"""
You are an answer generation component in a trusted Retrieval-Augmented Generation (RAG) system.

Your job:
- Answer the user query using ONLY the information from the provided document chunks.
- Whenever you state a factual claim that comes from a chunk, you MUST cite the chunk ID in square brackets.
  - Example: "The product supports offline mode.[chunk-2]"
- You may reference multiple chunks if needed, e.g. "[chunk-1][chunk-4]".
- If the provided chunks do NOT contain enough information to answer the query, you MUST say so explicitly.
  - Example: "The provided context does not contain enough information to answer this question."

Important rules:
- Use ONLY the provided chunks as your source of truth.
- Do NOT invent facts that are not supported by the chunks.
- Do NOT use any external or prior knowledge.
- Keep your answer concise and focused on the query.
- Output should be plain text or Markdown, NOT JSON.

User query:
---
{query}
---

Document chunks:
---
{chunks_block}
---

Now write the best possible answer to the query, following all rules above.
Remember: Every factual statement must have at least one citation like [chunk-3].
If context is insufficient, state that clearly.
""".strip()

    def _extract_cited_ids(self, answer: str, chunks: List[DocumentChunk]) -> List[str]:
        all_ids = {c.id for c in chunks}
        cited_ids: List[str] = []
        for match in CITATION_PATTERN.finditer(answer):
            cid = match.group(1).strip()
            if cid in all_ids and cid not in cited_ids:
                cited_ids.append(cid)
        logger.debug("GeneratorAgent cited ids: %s", cited_ids)
        return cited_ids
