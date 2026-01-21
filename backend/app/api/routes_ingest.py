# backend/app/api/routes_ingest.py

import json
import logging
import os

import redis
from fastapi import APIRouter, Depends

from app.models.schemas import IngestRequest
from app.pipeline.rag_orchestrator import RagOrchestrator
from app.services.ingestion import IngestionService

logger = logging.getLogger(__name__)
router = APIRouter()

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
INGESTION_QUEUE_NAME = os.getenv("INGESTION_QUEUE_NAME", "ingestion_jobs")


def get_redis_client() -> redis.Redis:
    return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True)


@router.post("/ingest")
async def ingest_endpoint(
    payload: IngestRequest,
    orchestrator: RagOrchestrator = Depends(RagOrchestrator.dependency),
):
    """
    Ingestion endpoint (plain text).

    - If async_mode == False (default): ingest synchronously.
    - If async_mode == True: enqueue a job for the worker.
    """
    if payload.async_mode:
        client = get_redis_client()
        job = {
            "document_id": payload.document_id,
            "text": payload.text,
            "source": payload.source,
            "metadata": payload.metadata or {},
        }
        client.rpush(INGESTION_QUEUE_NAME, json.dumps(job))
        logger.info("Queued ingestion job for document_id=%s", payload.document_id)
        return {"status": "queued"}

    # synchronous mode
    ingestion = IngestionService(embedder=orchestrator.embedder, qdrant=orchestrator.qdrant)
    await ingestion.ingest_plain_text(
        document_id=payload.document_id,
        text=payload.text,
        source=payload.source,
        metadata=payload.metadata or {},
    )
    logger.info("Ingested document_id=%s synchronously", payload.document_id)
    return {"status": "ok"}
