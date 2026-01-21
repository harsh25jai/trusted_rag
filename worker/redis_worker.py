# worker/redis_worker.py

import asyncio
import json
import logging
import os
import time

import redis

from app.core.logging import setup_logging
from app.services.llm_client import LLMClient
from app.services.embeddings import EmbeddingService
from app.services.qdrant_client import QdrantService
from app.services.ingestion import IngestionService

QUEUE_NAME = os.getenv("INGESTION_QUEUE_NAME", "ingestion_jobs")
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))


logger = logging.getLogger(__name__)


async def process_job(job: dict) -> None:
    """
    Process a single ingestion job.

    Expected job format:
    {
      "document_id": "...",
      "text": "...",
      "source": "...",
      "metadata": {...}
    }
    """
    llm_client = LLMClient()  # still used by agents if you add them later in worker
    embedder = EmbeddingService()
    qdrant = QdrantService()
    ingestion = IngestionService(embedder, qdrant)

    await ingestion.ingest_plain_text(
        document_id=job["document_id"],
        text=job["text"],
        source=job["source"],
        metadata=job.get("metadata", {}),
    )

    logger.info("Processed ingestion job for document_id=%s", job["document_id"])


def main() -> None:
    setup_logging()
    logger.info("Starting ingestion worker. Redis=%s:%d queue=%s", REDIS_HOST, REDIS_PORT, QUEUE_NAME)

    client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True)

    while True:
        try:
            result = client.blpop(QUEUE_NAME, timeout=5)

            # 🔹 When no job is available within timeout, result is None
            if result is None:
                continue

            queue_name, job_data = result
            logger.info("Received ingestion job from %s: %s", queue_name, job_data[:200])

            job = json.loads(job_data)
            asyncio.run(process_job(job))

        except KeyboardInterrupt:
            logger.info("Worker stopped by user")
            break
        except Exception as e:
            logger.exception("Error while processing job: %s", e)
            time.sleep(2)


if __name__ == "__main__":
    main()
