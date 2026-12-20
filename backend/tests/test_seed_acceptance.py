"""Acceptance tests for the dedicated #11 seed fixture."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import Chapter, Character, Relation, Work
from app.seed import (
    ACCEPTANCE_SOURCE_URL,
    CHARACTERS,
    RELATIONS,
    SeedSummary,
    seed_acceptance,
)
from scripts.seed_acceptance import main as seed_cli


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_seed_inserts_exactly_one_work_three_chapters_and_five_characters(migrated_database):
    _, _, engine = migrated_database
    with Session(engine) as session:
        summary = seed_acceptance(session)

        assert summary.chapters == 3
        assert summary.characters == 5
        assert summary.relations == 4
        assert _count(session, Work) == 1
        assert _count(session, Chapter) == 3
        assert _count(session, Character) == 5
        assert _count(session, Relation) == 4

        work = session.scalar(select(Work).where(Work.source_url == ACCEPTANCE_SOURCE_URL))
        assert work is not None
        assert work.id == summary.work_id
        chapters = session.scalars(
            select(Chapter).where(Chapter.work_id == work.id).order_by(Chapter.chapter_no)
        ).all()
        assert [chapter.chapter_no for chapter in chapters] == [1, 2, 3]
        assert all(chapter.content for chapter in chapters)

        characters = session.scalars(
            select(Character).where(Character.work_id == work.id).order_by(Character.id)
        ).all()
        assert [character.name for character in characters] == [row[0] for row in CHARACTERS]
        assert all(character.alias_list for character in characters)

        relations = session.scalars(
            select(Relation).where(Relation.work_id == work.id).order_by(Relation.id)
        ).all()
        assert [(row.weight, row.normalized_weight) for row in relations] == [
            (weight, normalized) for _, _, weight, normalized in RELATIONS
        ]


def test_seed_is_idempotent_and_reset_keeps_unrelated_works(migrated_database):
    _, _, engine = migrated_database
    with Session(engine) as session:
        unrelated = Work(title="不要动的作品", source_url="https://example.org/keep-me")
        session.add(unrelated)
        session.commit()

        first = seed_acceptance(session)
        again = seed_acceptance(session)
        assert again == first
        assert _count(session, Work) == 2
        assert _count(session, Chapter) == 3
        assert _count(session, Character) == 5

        reset = seed_acceptance(session, reset=True)
        assert isinstance(reset, SeedSummary)
        assert (reset.chapters, reset.characters, reset.relations) == (3, 5, 4)
        assert _count(session, Work) == 2
        assert _count(session, Chapter) == 3
        assert _count(session, Character) == 5
        kept = session.scalar(select(Work).where(Work.source_url == "https://example.org/keep-me"))
        assert kept is not None and kept.title == "不要动的作品"
        seeded_count = session.scalar(
            select(func.count()).select_from(Work).where(Work.source_url == ACCEPTANCE_SOURCE_URL)
        )
        assert seeded_count == 1


def test_seed_cli_runs_against_migrated_database(migrated_database, capsys):
    _, url, engine = migrated_database
    assert seed_cli(["--database-url", url]) == 0
    assert "3 章，5 人物" in capsys.readouterr().out

    with Session(engine) as session:
        assert _count(session, Work) == 1
        assert _count(session, Chapter) == 3
        assert _count(session, Character) == 5
