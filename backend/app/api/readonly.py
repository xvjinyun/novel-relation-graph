"""只读接口契约桩（#16 / #17 / #20 的数据来源）。

> 本模块是为「前端可先行开发」而提供的**最小实现**，#13（图谱数据查询与缓存接口）
> 与 #14（Elasticsearch 全文检索）落地后，应按 `docs/api-contract.md` 的同一契约替换，
> 前端无需改动。字段一经约定不得随意更名。

接口清单：
- GET /api/health                          健康检查
- GET /api/works                           作品列表（含统计量）
- GET /api/works/{work_id}/graph           人物关系图谱（节点 + 边）
- GET /api/works/{work_id}/characters/{id} 人物详情（关系 + 出场分布）
- GET /api/works/{work_id}/chapters/{no}   章节正文与情感值
- GET /api/works/{work_id}/sentiment       情感曲线数据
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import (
    AppearanceItem,
    ChapterDetail,
    ChapterSentiment,
    CharacterDetail,
    GraphEdge,
    GraphNode,
    GraphResponse,
    RelationItem,
    SentimentPoint,
    SentimentResponse,
    WorkSummary,
)
from app.models.entities import Chapter, Character, Relation, Sentiment, Work

router = APIRouter(prefix="/api", tags=["contract-stub"])

SessionDep = Annotated[Session, Depends(get_session)]


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": code, "message": message})


def _require_work(session: Session, work_id: int) -> Work:
    work = session.get(Work, work_id)
    if work is None:
        raise _not_found("WORK_NOT_FOUND", f"作品 {work_id} 不存在")
    return work


def _count_by_work(session: Session, model) -> dict[int, int]:
    rows = session.execute(select(model.work_id, func.count()).group_by(model.work_id)).all()
    return {work_id: count for work_id, count in rows}


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/works", response_model=list[WorkSummary])
def list_works(session: SessionDep) -> list[WorkSummary]:
    works = list(session.scalars(select(Work).order_by(Work.id)))
    chapter_counts = _count_by_work(session, Chapter)
    character_counts = _count_by_work(session, Character)
    relation_counts = _count_by_work(session, Relation)
    sentiment_rows = session.execute(
        select(Chapter.work_id, func.count())
        .join(Sentiment, Sentiment.chapter_id == Chapter.id)
        .group_by(Chapter.work_id)
    ).all()
    sentiment_counts = {work_id: count for work_id, count in sentiment_rows}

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


@router.get("/works/{work_id}/graph", response_model=GraphResponse)
def get_graph(
    work_id: int,
    request: Request,
    session: SessionDep,
    min_weight: Annotated[int, Query(ge=0, description="只返回权重大于等于该值的边")] = 0,
    limit: Annotated[int | None, Query(ge=1, le=1000, description="节点数量上限")] = None,
) -> GraphResponse:
    _require_work(session, work_id)
    node_limit = limit or request.app.state.settings.graph_node_limit

    characters = list(
        session.scalars(
            select(Character)
            .where(Character.work_id == work_id)
            .order_by(Character.mention_count.desc(), Character.id)
            .limit(node_limit + 1)
        )
    )
    truncated = len(characters) > node_limit
    kept = characters[:node_limit]
    kept_ids = {row.id for row in kept}

    relations = list(
        session.scalars(
            select(Relation)
            .where(Relation.work_id == work_id, Relation.weight >= min_weight)
            .order_by(Relation.weight.desc())
        )
    )
    edges = [
        GraphEdge(
            source=row.char_a,
            target=row.char_b,
            weight=row.weight,
            normalized_weight=row.normalized_weight,
        )
        for row in relations
        if row.char_a in kept_ids and row.char_b in kept_ids
    ]
    nodes = [
        GraphNode(
            id=row.id,
            name=row.name,
            mention_count=row.mention_count,
            alias_list=list(row.alias_list or []),
        )
        for row in kept
    ]
    return GraphResponse(work_id=work_id, nodes=nodes, edges=edges, truncated=truncated)


def _count_mentions(text: str, names: list[str]) -> int:
    """按「最长优先、非重叠」统计人名与别名出现次数，避免主名被别名重复计数。"""

    ordered = sorted({name for name in names if name}, key=len, reverse=True)
    if not text or not ordered:
        return 0
    pattern = re.compile("|".join(re.escape(name) for name in ordered))
    return sum(1 for _ in pattern.finditer(text))


@router.get("/works/{work_id}/characters/{character_id}", response_model=CharacterDetail)
def get_character(
    work_id: int,
    character_id: int,
    session: SessionDep,
) -> CharacterDetail:
    _require_work(session, work_id)
    character = session.get(Character, character_id)
    if character is None or character.work_id != work_id:
        raise _not_found("CHARACTER_NOT_FOUND", f"人物 {character_id} 不存在")

    names = {row.id: row.name for row in session.scalars(
        select(Character).where(Character.work_id == work_id)
    )}

    relations: list[RelationItem] = []
    for row in session.scalars(
        select(Relation)
        .where(
            Relation.work_id == work_id,
            (Relation.char_a == character_id) | (Relation.char_b == character_id),
        )
        .order_by(Relation.weight.desc(), Relation.id)
    ):
        other_id = row.char_b if row.char_a == character_id else row.char_a
        relations.append(
            RelationItem(
                character_id=other_id,
                name=names.get(other_id, f"人物 {other_id}"),
                weight=row.weight,
                normalized_weight=row.normalized_weight,
            )
        )
    relations.sort(key=lambda item: (-item.weight, item.character_id))

    lookup_names = [character.name, *(character.alias_list or [])]
    chapters = list(
        session.scalars(
            select(Chapter).where(Chapter.work_id == work_id).order_by(Chapter.chapter_no)
        )
    )
    appearance = [
        AppearanceItem(
            chapter_no=chapter.chapter_no,
            chapter_title=chapter.title,
            count=count,
        )
        for chapter in chapters
        for count in [_count_mentions(chapter.content or "", lookup_names)]
        if count > 0
    ]

    return CharacterDetail(
        id=character.id,
        work_id=character.work_id,
        name=character.name,
        alias_list=list(character.alias_list or []),
        mention_count=character.mention_count,
        relations=relations,
        appearance=appearance,
        total_chapters=len(chapters),
    )


@router.get("/works/{work_id}/chapters/{chapter_no}", response_model=ChapterDetail)
def get_chapter(
    work_id: int,
    chapter_no: int,
    session: SessionDep,
) -> ChapterDetail:
    _require_work(session, work_id)
    chapter = session.scalar(
        select(Chapter).where(Chapter.work_id == work_id, Chapter.chapter_no == chapter_no)
    )
    if chapter is None:
        raise _not_found("CHAPTER_NOT_FOUND", f"第 {chapter_no} 章不存在")
    sentiment = session.scalar(select(Sentiment).where(Sentiment.chapter_id == chapter.id))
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
    )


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
            select(Sentiment).join(Chapter, Sentiment.chapter_id == Chapter.id).where(
                Chapter.work_id == work_id
            )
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
