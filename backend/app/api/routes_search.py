"""全文检索 REST 接口（#14）：优先 Elasticsearch，故障时降级数据库 LIKE。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.models.entities import Work

router = APIRouter(prefix="/api", tags=["search"])

SessionDep = Annotated[Session, Depends(get_session)]
MAX_SEARCH_QUERY_CHARS = 200


class SearchRequest(BaseModel):
    """``query`` 为规范字段，同时接受 ``keyword`` 作为等价别名。"""

    query: str | None = Field(default=None, max_length=MAX_SEARCH_QUERY_CHARS)
    keyword: str | None = Field(default=None, max_length=MAX_SEARCH_QUERY_CHARS)
    work_id: int | None = Field(default=None, ge=1, description="可选：只检索指定作品")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=50)

    @model_validator(mode="after")
    def _resolve_keyword(self) -> SearchRequest:
        raw = self.query if self.query is not None else self.keyword
        cleaned = (raw or "").strip()
        if not cleaned:
            raise ValueError("检索关键字不能为空")
        if len(cleaned) > MAX_SEARCH_QUERY_CHARS:
            raise ValueError(f"检索关键字不能超过 {MAX_SEARCH_QUERY_CHARS} 字")
        self.query = cleaned
        return self


class SearchItem(BaseModel):
    work_id: int
    chapter_id: int | None = None
    chapter_no: int
    chapter_title: str | None = None
    snippet: str
    score: int = 0


class SearchResponse(BaseModel):
    query: str
    work_id: int | None = None
    source: str
    degraded: bool = False
    page: int
    page_size: int
    total: int
    items: list[SearchItem] = Field(default_factory=list)


@router.post("/search", response_model=SearchResponse, summary="章节全文检索（分页 + 高亮）")
def search_chapters(
    payload: SearchRequest, request: Request, session: SessionDep
) -> SearchResponse:
    if payload.work_id is not None and session.get(Work, payload.work_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "WORK_NOT_FOUND", "message": f"作品 {payload.work_id} 不存在"},
        )
    result = request.app.state.search_api_service.search_page(
        session,
        payload.work_id,
        payload.query or "",
        payload.page_size,
        page=payload.page,
    )
    items = [
        SearchItem(
            work_id=evidence.work_id or payload.work_id or 0,
            chapter_id=evidence.chapter_id,
            chapter_no=evidence.chapter_no,
            chapter_title=evidence.chapter_title,
            snippet=evidence.snippet,
            score=evidence.score,
        )
        for evidence in result.evidence
    ]
    return SearchResponse(
        query=payload.query or "",
        work_id=payload.work_id,
        source=result.source,
        degraded=result.degraded,
        page=payload.page,
        page_size=payload.page_size,
        total=result.total if result.total is not None else len(result.evidence),
        items=items,
    )
