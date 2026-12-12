"""RAG 问答接口（#19）。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.ai.client import LLMNotConfigured, LLMUnavailable
from app.ai.prompts import message_for_error
from app.ai.rag import InvalidQuestion, RagService
from app.api.readonly import SessionDep
from app.models.entities import Work

router = APIRouter(prefix="/api", tags=["ai"])


class QaRequest(BaseModel):
    question: str = Field(description="自然语言问题，长度 1–300 字")
    top_k: int = Field(default=4, ge=1, le=8, description="检索证据条数")


class QaEvidence(BaseModel):
    chapter_no: int
    chapter_title: str | None = None
    snippet: str
    score: int = 0


class QaResponse(BaseModel):
    work_id: int
    question: str
    answer: str
    found: bool
    source: str = "db"
    degraded: bool = False
    cached: bool = False
    citations: list[int] = Field(default_factory=list)
    evidence: list[QaEvidence] = Field(default_factory=list)
    model: str | None = None


def _rag(request: Request) -> RagService:
    return request.app.state.rag_service


@router.post("/works/{work_id}/qa", response_model=QaResponse, summary="基于原文证据的问答")
def ask(
    work_id: int, payload: QaRequest, request: Request, session: SessionDep
) -> QaResponse:
    if session.get(Work, work_id) is None:
        raise HTTPException(
            status_code=404, detail={"code": "WORK_NOT_FOUND", "message": f"作品 {work_id} 不存在"}
        )

    service = _rag(request)
    try:
        result = service.answer(session, work_id, payload.question, top_k=payload.top_k)
    except InvalidQuestion as exc:
        raise HTTPException(
            status_code=400, detail={"code": "INVALID_ARGUMENT", "message": str(exc)}
        ) from exc
    except (LLMNotConfigured, LLMUnavailable) as exc:
        code = "LLM_NOT_CONFIGURED" if isinstance(exc, LLMNotConfigured) else "LLM_UNAVAILABLE"
        raise HTTPException(
            status_code=503, detail={"code": code, "message": message_for_error(exc)}
        ) from exc

    return QaResponse(
        work_id=work_id,
        question=payload.question,
        answer=result.answer,
        found=result.found,
        source=result.source,
        degraded=result.degraded,
        cached=result.cached,
        citations=result.citations,
        evidence=[
            QaEvidence(
                chapter_no=item.chapter_no,
                chapter_title=item.chapter_title,
                snippet=item.snippet,
                score=item.score,
            )
            for item in result.evidence
        ],
        model=result.model,
    )
