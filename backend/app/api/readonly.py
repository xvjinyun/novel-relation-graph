"""尚未正式替换的只读接口契约桩。

> 作品列表已由 #12 的 `routes_works.py` 正式实现并从本模块移除；其余最小实现将按
> `docs/api-contract.md` 的同一契约逐步替换，前端无需改动。字段一经约定不得随意更名。

接口清单：
- GET /api/health                          健康检查
- GET /api/works/{work_id}/graph           人物关系图谱（节点 + 边）
- GET /api/works/{work_id}/characters/{id} 人物详情（关系 + 出场分布）
- GET /api/works/{work_id}/chapters/{no}   章节正文与情感值
- GET /api/works/{work_id}/sentiment       情感曲线数据
"""

from __future__ import annotations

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
)
from app.models.entities import Chapter, Character, Relation, Sentiment, Work
from app.textutil import count_mentions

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
        for count in [count_mentions(chapter.content or "", lookup_names)]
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
