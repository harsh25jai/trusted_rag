# backend/app/services/llm_client.py

import logging
from typing import Any, Dict

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMClient:
    """
    Thin async wrapper around Ollama HTTP API for text generation.

    For now we use:
    - /api/generate for text completion, If that returns 404, fall back to /api/chat
    - In v2, embeddings are computed locally via sentence-transformers.
    """

    def __init__(self) -> None:
        self.base_url = settings.llm_base_url.rstrip("/")
        self.model = settings.llm_model_name
        self.timeout = settings.llm_timeout_seconds

    async def generate(self, prompt: str, temperature: float = 0.1) -> str:
        """
        Generate text using Ollama.

        Strategy:
        1. Try /api/generate
        2. If 404, try /api/chat
        """
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                # ---- Try /api/generate ----
                gen_url = f"{self.base_url}/api/generate"
                gen_payload: Dict[str, Any] = {
                    "model": self.model,
                    "prompt": prompt,
                    "temperature": temperature,
                    "stream": False,
                }

                logger.debug("LLM generate via /api/generate")
                resp = await client.post(gen_url, json=gen_payload)

                if resp.status_code == 404:
                    logger.warning("Ollama /api/generate returned 404. Falling back to /api/chat.")
                else:
                    resp.raise_for_status()
                    data = resp.json()
                    # Common Ollama response format:
                    # {"model":"...", "created_at":"...", "response":"...", "done":true, ...}
                    text = data.get("response", "")
                    logger.debug("LLM /api/generate response length=%d, status=%d", len(text), resp.status_code)
                    return text
            except httpx.ReadTimeout:
                logger.error("LLM /api/generate timed out after %s seconds", self.timeout)
                raise

            # ---- Fallback: /api/chat ----
            try:
                chat_url = f"{self.base_url}/api/chat"
                chat_payload: Dict[str, Any] = {
                    "model": self.model,
                    "messages": [
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": temperature,
                    "stream": False,
                }

                logger.debug("LLM generate via /api/chat fallback")
                resp = await client.post(chat_url, json=chat_payload)
                resp.raise_for_status()
                data = resp.json()

                # Typical Ollama chat response:
                # {
                #   "model": "...",
                #   "created_at": "...",
                #   "message": {"role": "assistant", "content": "..."},
                #   "done": true,
                #   ...
                # }
                message = data.get("message") or {}
                text = message.get("content", "") or data.get("response", "")
                logger.debug("LLM /api/chat response length=%d, status=%d", len(text), resp.status_code)
                return text
            except httpx.ReadTimeout:
                logger.error("LLM /api/generate timed out after %s seconds", self.timeout)
                raise