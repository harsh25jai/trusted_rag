# backend/app/models/domain.py

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class DocumentChunk:
    id: str
    document_id: str
    text: str
    source: str
    metadata: Dict[str, Any]


@dataclass
class AnswerSentenceCheck:
    sentence: str
    status: str  # "supported" | "unsupported" | "contradicted"
    supporting_sources: List[str]


@dataclass
class FactCheckResult:
    factual_score: float
    sentence_checks: List[AnswerSentenceCheck]
    has_contradictions: bool
