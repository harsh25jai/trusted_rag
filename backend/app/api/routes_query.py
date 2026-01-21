# backend/app/api/routes_query.py

from fastapi import APIRouter, Depends

from app.models.schemas import QueryRequest, QueryResponse
from app.pipeline.rag_orchestrator import RagOrchestrator

router = APIRouter()


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(
    payload: QueryRequest,
    orchestrator: RagOrchestrator = Depends(RagOrchestrator.dependency),
) -> QueryResponse:
    return await orchestrator.run_query(payload)
