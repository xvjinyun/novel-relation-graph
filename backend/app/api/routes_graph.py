"""图谱与人物 REST 接口（#13）。

图谱读取走 ``GraphService``：完整快照按 work_id 缓存在 ``app.state.graph_cache``，
每次请求再按节点上限/边权重切片，保持 ``docs/api-contract.md`` 的字段和语义。
人物详情与出场分布沿用既有契约，替换 readonly.py 中的临时实现。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import (
    AppearanceItem,
    CharacterDetail,
    CharacterSummary,
    GraphResponse,
    RelationItem,
)
from app.graph_service import GraphService
from app.models.entities import Chapter, Character, Relation, Work
from app.textutil import count_mentions

router = APIRouter(prefix="/api", tags=["graph"])

SessionDep = Annotated[Session, Depends(get_session)]


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": code, "message": message})


def _require_work(session: Session, work_id: int) -> Work:
    work = session.get(Work, work_id)
    if work is None:
        raise _not_found("WORK_NOT_FOUND", f"作品 {work_id} 不存在")
    return work


def _graph_service(request: Request) -> GraphService:
    return request.app.state.graph_service


GraphServiceDep = Annotated[GraphService, Depends(_graph_service)]


@router.get("/works/{work_id}/graph", response_model=GraphResponse, summary="人物关系图谱")
def get_graph(
    work_id: int,
    request: Request,
    session: SessionDep,
    service: GraphServiceDep,
    min_weight: Annotated[int, Query(ge=0, description="只返回权重大于等于该值的边")] = 0,
    limit: Annotated[int | None, Query(ge=1, le=1000, description="节点数量上限")] = None,
) -> GraphResponse:
    _require_work(session, work_id)
    node_limit = limit or request.app.state.settings.graph_node_limit
    return service.graph(session, work_id, min_weight=min_weight, node_limit=node_limit)


@router.get(
    "/works/{work_id}/characters",
    response_model=list[CharacterSummary],
    summary="人物列表（按总频次降序）",
)
def list_characters(work_id: int, session: SessionDep) -> list[CharacterSummary]:
    _require_work(session, work_id)
    characters = session.scalars(
        select(Character)
        .where(Character.work_id == work_id)
        .order_by(Character.mention_count.desc(), Character.id)
    )
    return [
        CharacterSummary(
            id=row.id,
            name=row.name,
            alias_list=list(row.alias_list or []),
            mention_count=row.mention_count,
        )
        for row in characters
    ]


@router.get(
    "/works/{work_id}/characters/{character_id}",
    response_model=CharacterDetail,
    summary="人物详情（主要关系与逐章出场分布）",
)
def get_character(
    work_id: int,
    character_id: int,
    session: SessionDep,
) -> CharacterDetail:
    _require_work(session, work_id)
    character = session.get(Character, character_id)
    if character is None or character.work_id != work_id:
        raise _not_found("CHARACTER_NOT_FOUND", f"人物 {character_id} 不存在")

    names = {
        row.id: row.name
        for row in session.scalars(select(Character).where(Character.work_id == work_id))
    }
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
