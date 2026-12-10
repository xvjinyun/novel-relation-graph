"""AI 接口（#18 摘要与人物小传；#19 的问答在 routes_qa.py 中）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.ai.client import LLMNotConfigured, LLMUnavailable
from app.ai.prompts import PROMPT_VERSION, message_for_error
from app.ai.service import AiService, AiTargetNotFound
from app.api.readonly import SessionDep
from app.models.entities import Character

router = APIRouter(prefix="/api", tags=["ai"])


class SummaryRequest(BaseModel):
    refresh: bool = Field(default=False, description="忽略缓存重新生成")


class SummaryResponse(BaseModel):
    work_id: int
    chapter_no: int
    summary: str
    cached: bool
    model: str | None = None
    prompt_version: str = PROMPT_VERSION


class BioResponse(BaseModel):
    work_id: int
    character_id: int
    name: str
    bio: str
    cached: bool
    model: str | None = None
    prompt_version: str = PROMPT_VERSION


def get_ai_service(request: Request) -> AiService:
    return request.app.state.ai_service


AiServiceDep = Annotated[AiService, Depends(get_ai_service)]


def _unavailable(exc: Exception) -> HTTPException:
    code = "LLM_NOT_CONFIGURED" if isinstance(exc, LLMNotConfigured) else "LLM_UNAVAILABLE"
    return HTTPException(status_code=503, detail={"code": code, "message": message_for_error(exc)})


def _not_found(exc: AiTargetNotFound) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": exc.code, "message": str(exc)})


@router.post(
    "/works/{work_id}/chapters/{chapter_no}/summary",
    response_model=SummaryResponse,
    summary="生成章节摘要（结果入库缓存，重复调用不再计费）",
)
def create_summary(
    work_id: int,
    chapter_no: int,
    session: SessionDep,
    service: AiServiceDep,
    payload: SummaryRequest | None = None,
) -> SummaryResponse:
    refresh = bool(payload.refresh) if payload else False
    try:
        result = service.summarize_chapter(session, work_id, chapter_no, refresh=refresh)
    except AiTargetNotFound as exc:
        raise _not_found(exc) from exc
    except (LLMNotConfigured, LLMUnavailable) as exc:
        raise _unavailable(exc) from exc
    return SummaryResponse(
        work_id=work_id,
        chapter_no=chapter_no,
        summary=result.text,
        cached=result.cached,
        model=result.model,
        prompt_version=result.prompt_version,
    )


@router.get(
    "/works/{work_id}/characters/{character_id}/bio",
    response_model=BioResponse,
    summary="生成人物小传（结果入库缓存）",
)
def get_character_bio(
    work_id: int,
    character_id: int,
    session: SessionDep,
    service: AiServiceDep,
    refresh: Annotated[bool, Query(description="忽略缓存重新生成")] = False,
) -> BioResponse:
    try:
        result = service.character_bio(session, work_id, character_id, refresh=refresh)
    except AiTargetNotFound as exc:
        raise _not_found(exc) from exc
    except (LLMNotConfigured, LLMUnavailable) as exc:
        raise _unavailable(exc) from exc

    character = session.get(Character, character_id)
    return BioResponse(
        work_id=work_id,
        character_id=character_id,
        name=character.name if character else "",
        bio=result.text,
        cached=result.cached,
        model=result.model,
        prompt_version=result.prompt_version,
    )
