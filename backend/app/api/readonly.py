"""尚未正式替换的只读接口契约桩（情感曲线）。

> 作品、章节、图谱与人物接口已由各自正式路由实现并从本模块移除。
> 本模块仅保留健康检查与情感曲线的最小查询，后续按 ``docs/api-contract.md``
> 的同一契约替换时前端无需改动。

接口清单：
- GET /api/health                    健康检查
- GET /api/works/{work_id}/sentiment 情感曲线数据
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import SentimentPoint, SentimentResponse
from app.models.entities import Chapter, Sentiment, Work

router = APIRouter(prefix="/api", tags=["contract-stub"])

SessionDep = Annotated[Session, Depends(get_session)]


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": code, "message": message})


def _require_work(session: Session, work_id: int) -> Work:
    work = session.get(Work, work_id)
    if work is None:
        raise _not_found("WORK_NOT_FOUND", f"作品 {work_id} 不存在")
    return work


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/works/{work_id}/sentiment", response_model=SentimentResponse)
def get_sentiment(
    work_id: int,
    session: SessionDep,
) -> SentimentResponse:
    _require_work(session, work_id)
    chapters = list(
        session.scalars(
            select(Chapter).where(Chapter.work_id == work_id).order_by(Chapter.chapter_no)
        )
    )
    scores = {
        row.chapter_id: row
        for row in session.scalars(
            select(Sentiment)
            .join(Chapter, Sentiment.chapter_id == Chapter.id)
            .where(Chapter.work_id == work_id)
        )
    }
    points: list[SentimentPoint] = []
    pending = False
    for chapter in chapters:
        row = scores.get(chapter.id)
        if row is None:
            pending = True
            points.append(
                SentimentPoint(
                    chapter_no=chapter.chapter_no, title=chapter.title, score=0.0, status="pending"
                )
            )
        else:
            points.append(
                SentimentPoint(
                    chapter_no=chapter.chapter_no,
                    title=chapter.title,
                    score=row.score,
                    status=row.status,
                )
            )
    return SentimentResponse(
        work_id=work_id,
        total_chapters=len(chapters),
        pending=pending,
        points=points,
    )
