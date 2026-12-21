from __future__ import annotations

from collections.abc import Iterable, Mapping

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, aliased

from app.graph_cache import invalidate_graph_caches
from app.models.entities import Chapter, Character, CharacterAlias, Relation, Sentiment
from app.nlp.alias import AliasEntry
from app.nlp.cooccurrence import RelationEdge
from app.nlp.sentiment import SentimentResult


def save_character_counts(session: Session, work_id: int, totals: Mapping[str, int]) -> int:
    if not totals:
        return 0
    existing = {
        row.name: row
        for row in session.scalars(select(Character).where(Character.work_id == work_id))
    }
    for name, count in totals.items():
        row = existing.get(name)
        if row is None:
            row = Character(work_id=work_id, name=name, alias_list=[], mention_count=count)
            session.add(row)
            existing[name] = row
        else:
            row.mention_count = count
    session.flush()
    invalidate_graph_caches(work_id)
    return len(totals)


def save_aliases(session: Session, work_id: int, entries: Iterable[AliasEntry]) -> int:
    entry_list = list(entries)
    session.execute(delete(CharacterAlias).where(CharacterAlias.work_id == work_id))
    grouped: dict[str, list[str]] = {}
    for entry in entry_list:
        session.add(
            CharacterAlias(
                work_id=work_id,
                main_name=entry.main_name,
                alias=entry.alias,
                source=entry.source,
                confirmed=entry.confirmed,
            )
        )
        grouped.setdefault(entry.main_name, []).append(entry.alias)

    characters = {
        row.name: row
        for row in session.scalars(select(Character).where(Character.work_id == work_id))
    }
    for main_name, aliases in grouped.items():
        row = characters.get(main_name)
        if row is not None:
            row.alias_list = sorted(set(aliases))
    session.flush()
    invalidate_graph_caches(work_id)
    return len(entry_list)


def _ensure_characters(
    session: Session, work_id: int, names: Iterable[str]
) -> dict[str, Character]:
    existing = {
        row.name: row
        for row in session.scalars(select(Character).where(Character.work_id == work_id))
    }
    for name in names:
        if name in existing:
            continue
        row = Character(work_id=work_id, name=name, alias_list=[], mention_count=0)
        session.add(row)
        session.flush()
        existing[name] = row
    return existing


def replace_relations(session: Session, work_id: int, edges: Iterable[RelationEdge]) -> int:
    edge_list = list(edges)
    session.execute(delete(Relation).where(Relation.work_id == work_id))
    if not edge_list:
        session.flush()
        invalidate_graph_caches(work_id)
        return 0
    names = {edge.char_a for edge in edge_list} | {edge.char_b for edge in edge_list}
    characters = _ensure_characters(session, work_id, names)
    for edge in edge_list:
        session.add(
            Relation(
                work_id=work_id,
                char_a=characters[edge.char_a].id,
                char_b=characters[edge.char_b].id,
                weight=edge.weight,
                normalized_weight=edge.normalized_weight,
            )
        )
    session.flush()
    invalidate_graph_caches(work_id)
    return len(edge_list)


def load_top_relations(
    session: Session, work_id: int, limit: int = 20
) -> list[tuple[str, str, int, float]]:
    char_a = aliased(Character)
    char_b = aliased(Character)
    statement = (
        select(char_a.name, char_b.name, Relation.weight, Relation.normalized_weight)
        .join(char_a, Relation.char_a == char_a.id)
        .join(char_b, Relation.char_b == char_b.id)
        .where(Relation.work_id == work_id)
        .order_by(Relation.weight.desc(), char_a.name, char_b.name)
        .limit(limit)
    )
    return [tuple(row) for row in session.execute(statement)]


def replace_sentiments(
    session: Session,
    work_id: int,
    results: Iterable[tuple[int, SentimentResult]],
) -> int:
    result_list = list(results)
    chapter_map = {
        chapter_no: chapter_id
        for chapter_id, chapter_no in session.execute(
            select(Chapter.id, Chapter.chapter_no).where(Chapter.work_id == work_id)
        )
    }
    if chapter_map:
        session.execute(delete(Sentiment).where(Sentiment.chapter_id.in_(chapter_map.values())))
    written = 0
    for chapter_no, result in result_list:
        chapter_id = chapter_map.get(chapter_no)
        if chapter_id is None:
            continue
        session.add(
            Sentiment(
                chapter_id=chapter_id,
                score=result.score,
                status=result.status,
            )
        )
        written += 1
    session.flush()
    return written


def load_sentiments(session: Session, work_id: int) -> list[tuple[int, float, str]]:
    statement = (
        select(Chapter.chapter_no, Sentiment.score, Sentiment.status)
        .join(Sentiment, Sentiment.chapter_id == Chapter.id)
        .where(Chapter.work_id == work_id)
        .order_by(Chapter.chapter_no)
    )
    return [tuple(row) for row in session.execute(statement)]
