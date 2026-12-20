"""作品 REST 接口（#12）。

写接口创建作品并把采集任务放入 ``app.state.task_queue``；读接口沿用
``docs/api-contract.md`` 的字段与结构化错误，替换 ``readonly.py`` 中作品列表的契约桩。
章节接口见 ``routes_chapters.py``。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import (
    WorkCreateRequest,
    WorkCreateResponse,
    WorkDetail,
    WorkSummary,
)
from app.models.entities import Chapter, Character, Relation, Sentiment, Work

router = APIRouter(prefix="/api", tags=["works"])

SessionDep = Annotated[Session, Depends(get_session)]


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": code, "message": message})


def _require_work(session: Session, work_id: int) -> Work:
    work = session.get(Work, work_id)
    if work is None:
        raise _not_found("WORK_NOT_FOUND", f"作品 {work_id} 不存在")
    return work


def _conflict(work_id: int) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "WORK_ALREADY_EXISTS",
            "message": f"该 source_url 已绑定的作品 {work_id}，不能重复创建采集任务",
        },
    )


def _counts_by_work(session: Session, model, work_ids: list[int]) -> dict[int, int]:
    if not work_ids:
        return {}
    rows = session.execute(
        select(model.work_id, func.count())
        .where(model.work_id.in_(work_ids))
        .group_by(model.work_id)
    ).all()
    return {work_id: count for work_id, count in rows}


def _sentiment_counts_by_work(session: Session, work_ids: list[int]) -> dict[int, int]:
    if not work_ids:
        return {}
    rows = session.execute(
        select(Chapter.work_id, func.count())
        .join(Sentiment, Sentiment.chapter_id == Chapter.id)
        .where(Chapter.work_id.in_(work_ids))
        .group_by(Chapter.work_id)
    ).all()
    return {work_id: count for work_id, count in rows}


def _summaries(session: Session, works: list[Work]) -> list[WorkSummary]:
    ids = [work.id for work in works]
    chapter_counts = _counts_by_work(session, Chapter, ids)
    character_counts = _counts_by_work(session, Character, ids)
    relation_counts = _counts_by_work(session, Relation, ids)
    sentiment_counts = _sentiment_counts_by_work(session, ids)

    summaries: list[WorkSummary] = []
    for work in works:
        chapter_count = chapter_counts.get(work.id, 0)
        summaries.append(
            WorkSummary(
                id=work.id,
                title=work.title,
                author=work.author,
                chapter_count=chapter_count,
                character_count=character_counts.get(work.id, 0),
                relation_count=relation_counts.get(work.id, 0),
                sentiment_ready=chapter_count > 0
                and sentiment_counts.get(work.id, 0) >= chapter_count,
            )
        )
    return summaries


@router.post(
    "/works",
    response_model=WorkCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="创建作品并提交采集任务入队",
)
def create_work(
    payload: WorkCreateRequest,
    request: Request,
    session: SessionDep,
) -> WorkCreateResponse:
    existing_id = session.scalar(select(Work.id).where(Work.source_url == payload.source_url))
    if existing_id is not None:
        raise _conflict(existing_id)

    work = Work(
        title=payload.title,
        author=payload.author,
        source_url=payload.source_url,
    )
    session.add(work)
    try:
        session.flush()
    except IntegrityError as exc:
        # Concurrent requests can both pass the lookup above; the database's
        # unique constraint is the final arbiter and still maps to 409.
        session.rollback()
        winner_id = session.scalar(select(Work.id).where(Work.source_url == payload.source_url))
        raise _conflict(winner_id or 0) from exc

    task = request.app.state.task_queue.enqueue(
        work_id=work.id,
        title=work.title,
        source_url=payload.source_url,
    )
    return WorkCreateResponse(task_id=task.task_id, work_id=work.id, status=task.status)


@router.get("/works", response_model=list[WorkSummary], summary="作品列表（可选分页）")
def list_works(
    session: SessionDep,
    response: Response,
    offset: Annotated[int, Query(ge=0, description="跳过的作品数")] = 0,
    limit: Annotated[
        int | None, Query(ge=1, le=200, description="本页最多返回的作品数，缺省返回全部")
    ] = None,
) -> list[WorkSummary]:
    total = session.scalar(select(func.count()).select_from(Work)) or 0
    statement = select(Work).order_by(Work.id).offset(offset)
    if limit is not None:
        statement = statement.limit(limit)
    works = list(session.scalars(statement))
    # 响应体保持前端既有的数组形状；分页总数通过标准响应头提供，不破坏契约。
    response.headers["X-Total-Count"] = str(total)
    return _summaries(session, works)


@router.get("/works/{work_id}", response_model=WorkDetail, summary="作品详情（含统计量）")
def get_work(work_id: int, session: SessionDep) -> WorkDetail:
    work = _require_work(session, work_id)
    summary = _summaries(session, [work])[0]
    return WorkDetail(
        **summary.model_dump(),
        source_url=work.source_url,
        license_note=work.license_note,
    )
