# backend/app/agents/factcheck_agent.py

import json
import logging
from typing import List

from app.models.domain import AnswerSentenceCheck, DocumentChunk, FactCheckResult
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


class FactCheckAgent:
    def __init__(self, llm_client: LLMClient) -> None:
        self.llm = llm_client

    async def run(
        self,
        query: str,
        chunks: List[DocumentChunk],
        answer: str,
    ) -> FactCheckResult:
        chunks_block = self._build_chunks_block(chunks)
        prompt = self._build_prompt(query, chunks_block, answer)
        raw_output = await self.llm.generate(prompt, temperature=0.0)

        try:
            return self._parse_output(raw_output)
        except Exception:
            logger.error("Failed to parse FactCheckAgent output: %s", raw_output[:500])
            # pessimistic fallback
            return FactCheckResult(
                factual_score=0.0,
                sentence_checks=[],
                has_contradictions=True,
            )

    def _build_chunks_block(self, chunks: List[DocumentChunk]) -> str:
        parts: List[str] = []
        for c in chunks:
            parts.append(f"[{c.id}]\n{c.text}\n")
        return "\n".join(parts)

    def _build_prompt(self, query: str, chunks_block: str, answer: str) -> str:
        return f"""
You are a factuality checker for a Retrieval-Augmented Generation (RAG) system.

Your task:
- You will receive:
  - The user's original query.
  - A set of document chunks (the only trusted sources).
  - An answer that was generated based on those chunks.
- You must evaluate the answer sentence by sentence.

For each sentence:
- Determine if it is:
  - "supported" by the document chunks,
  - "unsupported" (not backed by any chunk), or
  - "contradicted" (conflicts with the chunks).
- When a sentence is supported, list the chunk IDs that support it.
- When a sentence is contradicted, list the chunk IDs that contradict it.

You must also:
- Compute a factual score between 0 and 1.
  - Higher score means more sentences are supported and there are no contradictions.
- Indicate whether there are ANY contradictions in the answer.

Important rules:
- Use ONLY the provided document chunks as evidence.
- Do NOT use any external knowledge.
- You MUST output a single JSON object only.
- Do NOT include any explanation or text outside the JSON.

JSON schema:
{{
  "factual_score": <float between 0 and 1>,
  "has_contradictions": <true or false>,
  "sentence_checks": [
    {{
      "sentence": "<the exact sentence text>",
      "status": "supported" | "unsupported" | "contradicted",
      "sources": ["chunk-1", "chunk-2"]
    }}
  ]
}}

User query:
---
{query}
---

Document chunks:
---
{chunks_block}
---

Generated answer:
---
{answer}
---

Now:
1. Split the answer into sentences.
2. Evaluate each sentence against the document chunks.
3. Return ONLY the JSON object as described above.
""".strip()

    def _parse_output(self, text: str) -> FactCheckResult:
        data = json.loads(text)
        factual_score = float(data.get("factual_score", 0.0))
        has_contradictions = bool(data.get("has_contradictions", False))
        checks_raw = data.get("sentence_checks", [])
        sentence_checks: List[AnswerSentenceCheck] = []
        for item in checks_raw:
            sentence_checks.append(
                AnswerSentenceCheck(
                    sentence=str(item.get("sentence", "")),
                    status=str(item.get("status", "")),
                    supporting_sources=[str(s) for s in item.get("sources", [])],
                )
            )
        return FactCheckResult(
            factual_score=factual_score,
            sentence_checks=sentence_checks,
            has_contradictions=has_contradictions,
        )
