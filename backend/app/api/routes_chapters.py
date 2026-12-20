"""章节列表与章节正文 REST 接口（#12）。

字段与语义沿用 ``docs/api-contract.md``：列表按章节号升序分页，详情返回正文、
情感值（可能为 null）和全书总章节数。图谱/情感曲线等只读契约桩仍留在 readonly.py。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import (
    ChapterDetail,
    ChapterListItem,
    ChapterListResponse,
    ChapterSentiment,
)
from app.models.entities import Chapter, Sentiment, Work

router = APIRouter(prefix="/api", tags=["chapters"])

SessionDep = Annotated[Session, Depends(get_session)]


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": code, "message": message})


def _require_work(session: Session, work_id: int) -> Work:
    work = session.get(Work, work_id)
    if work is None:
        raise _not_found("WORK_NOT_FOUND", f"作品 {work_id} 不存在")
    return work


@router.get(
    "/works/{work_id}/chapters",
    response_model=ChapterListResponse,
    summary="章节列表（按章节号升序，支持分页）",
)
def list_chapters(
    work_id: int,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0, description="跳过的章节数")] = 0,
    limit: Annotated[int, Query(ge=1, le=200, description="每页章节数")] = 50,
) -> ChapterListResponse:
    _require_work(session, work_id)
    total = (
        session.scalar(select(func.count()).select_from(Chapter).where(Chapter.work_id == work_id))
        or 0
    )
    chapters = list(
        session.scalars(
            select(Chapter)
            .where(Chapter.work_id == work_id)
            .order_by(Chapter.chapter_no, Chapter.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return ChapterListResponse(
        items=[
            ChapterListItem(
                id=row.id,
                chapter_no=row.chapter_no,
                title=row.title,
                content_length=len(row.content or ""),
            )
            for row in chapters
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/works/{work_id}/chapters/{chapter_no}",
    response_model=ChapterDetail,
    summary="章节正文与情感值",
)
def get_chapter(work_id: int, chapter_no: int, session: SessionDep) -> ChapterDetail:
    _require_work(session, work_id)
    chapter = session.scalar(
        select(Chapter).where(Chapter.work_id == work_id, Chapter.chapter_no == chapter_no)
    )
    if chapter is None:
        raise _not_found("CHAPTER_NOT_FOUND", f"第 {chapter_no} 章不存在")
    sentiment = session.scalar(select(Sentiment).where(Sentiment.chapter_id == chapter.id))
    total_chapters = session.scalar(
        select(func.count()).select_from(Chapter).where(Chapter.work_id == work_id)
    )
    return ChapterDetail(
        work_id=work_id,
        chapter_no=chapter.chapter_no,
        title=chapter.title,
        content=chapter.content or "",
        sentiment=(
            ChapterSentiment(score=sentiment.score, status=sentiment.status)
            if sentiment is not None
            else None
        ),
        total_chapters=int(total_chapters or 0),
    )
