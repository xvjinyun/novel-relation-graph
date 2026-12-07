from __future__ import annotations

from sqlalchemy import select

from app.models.entities import Chapter, Character, CharacterAlias, Relation, Sentiment, Work
from app.nlp.alias import AliasEntry
from app.nlp.cooccurrence import RelationEdge
from app.nlp.sentiment import SentimentResult
from app.repository import (
    load_sentiments,
    load_top_relations,
    replace_relations,
    replace_sentiments,
    save_aliases,
    save_character_counts,
)


def make_work(session) -> Work:
    work = Work(title="红楼梦")
    session.add(work)
    session.flush()
    return work


def test_empty_counts_do_not_write(session):
    work = make_work(session)
    assert save_character_counts(session, work.id, {}) == 0
    assert session.scalars(select(Character)).all() == []


def test_character_counts_are_upserted(session):
    work = make_work(session)
    assert save_character_counts(session, work.id, {"贾宝玉": 3, "林黛玉": 2}) == 2
    assert save_character_counts(session, work.id, {"贾宝玉": 5}) == 1
    rows = {row.name: row.mention_count for row in session.scalars(select(Character))}
    assert rows == {"贾宝玉": 5, "林黛玉": 2}


def test_relations_are_replaced_and_loaded_sorted(session):
    work = make_work(session)
    edges = [
        RelationEdge("贾宝玉", "林黛玉", 3, 1.0),
        RelationEdge("贾宝玉", "薛宝钗", 2, 2 / 3),
    ]
    assert replace_relations(session, work.id, edges) == 2
    loaded = load_top_relations(session, work.id)
    assert loaded[0][:3] == ("贾宝玉", "林黛玉", 3)
    assert replace_relations(session, work.id, [RelationEdge("林黛玉", "薛宝钗", 1, 1.0)]) == 1
    assert len(session.scalars(select(Relation)).all()) == 1


def test_aliases_saved_and_character_alias_list_updated(session):
    work = make_work(session)
    save_character_counts(session, work.id, {"林黛玉": 5})
    entries = [
        AliasEntry(main_name="林黛玉", alias="颦儿", source="manual", confirmed=True),
        AliasEntry(main_name="林黛玉", alias="林姑娘", source="manual", confirmed=True),
    ]
    assert save_aliases(session, work.id, entries) == 2
    rows = session.scalars(select(CharacterAlias)).all()
    assert {row.alias for row in rows} == {"颦儿", "林姑娘"}
    character = session.scalars(select(Character).where(Character.name == "林黛玉")).one()
    assert character.alias_list == ["林姑娘", "颦儿"]


def test_sentiments_replaced_and_empty_flagged(session):
    work = make_work(session)
    session.add_all(
        [
            Chapter(work_id=work.id, chapter_no=1, title="一", content="欢喜。"),
            Chapter(work_id=work.id, chapter_no=2, title="二", content=""),
        ]
    )
    session.flush()
    results = [
        (1, SentimentResult(1, 0.8, "ok", 2, 5.0)),
        (2, SentimentResult(2, 0.0, "empty", 0, 0.0)),
    ]
    assert replace_sentiments(session, work.id, results) == 2
    assert load_sentiments(session, work.id) == [(1, 0.8, "ok"), (2, 0.0, "empty")]
    assert replace_sentiments(session, work.id, [(1, SentimentResult(1, 0.5, "ok", 1, 3.0))]) == 1
    assert len(session.scalars(select(Sentiment)).all()) == 1


def test_sentiments_skip_unknown_chapter(session):
    work = make_work(session)
    session.add(Chapter(work_id=work.id, chapter_no=1, title="一", content="正文"))
    session.flush()
    results = [(99, SentimentResult(99, 0.0, "empty", 0, 0.0))]
    assert replace_sentiments(session, work.id, results) == 0
