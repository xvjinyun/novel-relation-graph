"""Schema tests for the #11 Alembic baseline."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import Base, Chapter, Work

REVISION = "20261220_0001"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"
DOMAIN_TABLES = {
    "work",
    "chapter",
    "character",
    "character_alias",
    "relation",
    "sentiment",
    "crawl_record",
    "crawl_run",
    "ai_cache",
}


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _domain_tables(engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_upgrade_head_creates_exact_orm_schema(migrated_database):
    _, _, engine = migrated_database

    assert DOMAIN_TABLES == set(Base.metadata.tables) == _domain_tables(engine)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == REVISION
        # compare_metadata reports missing/extra tables, columns, types, indexes
        # and constraints. It returns an empty list only when DB == ORM metadata.
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []


def test_upgrade_creates_required_unique_indexes_and_foreign_keys(migrated_database):
    _, _, engine = migrated_database
    inspector = inspect(engine)

    assert {
        "uq_chapter_work_no",
        "uq_character_work_name",
        "uq_relation_work_pair",
        "uq_alias_work_alias",
        "uq_sentiment_chapter",
    } <= {
        constraint["name"]
        for table in ("chapter", "character", "relation", "character_alias", "sentiment")
        for constraint in inspector.get_unique_constraints(table)
    }

    fingerprint = [
        index
        for index in inspector.get_indexes("crawl_record")
        if index["name"] == "ix_crawl_record_url_fingerprint"
    ]
    assert len(fingerprint) == 1
    assert fingerprint[0]["unique"]

    indexes = {
        table: {index["name"] for index in inspector.get_indexes(table)}
        for table in ("chapter", "character", "character_alias", "relation", "sentiment")
    }
    assert "ix_chapter_work_id" in indexes["chapter"]
    assert "ix_character_work_id" in indexes["character"]
    assert {"ix_character_alias_work_id", "ix_character_alias_main_name"} <= indexes[
        "character_alias"
    ]
    assert "ix_relation_work_id" in indexes["relation"]
    assert "ix_sentiment_chapter_id" in indexes["sentiment"]

    assert {fk["referred_table"] for fk in inspector.get_foreign_keys("relation")} == {
        "work",
        "character",
    }
    assert inspector.get_foreign_keys("sentiment")[0]["referred_table"] == "chapter"
    assert {fk["referred_table"] for fk in inspector.get_foreign_keys("crawl_record")} == {"work"}


def test_downgrade_base_drops_every_domain_table_and_upgrade_is_repeatable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    url = sqlite_url(tmp_path / "roundtrip.db")
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(ALEMBIC_INI))
    engine = create_engine(url)
    try:
        command.upgrade(config, "head")
        assert _domain_tables(engine) == DOMAIN_TABLES

        command.downgrade(config, "base")
        assert _domain_tables(engine) == set()

        # Remaining structure is only Alembic's own bookkeeping table.
        assert "alembic_version" in inspect(engine).get_table_names()

        command.upgrade(config, "head")
        assert _domain_tables(engine) == DOMAIN_TABLES
    finally:
        engine.dispose()


def test_alembic_config_contains_no_database_password():
    config = Config(str(ALEMBIC_INI))
    configured_url = config.get_main_option("sqlalchemy.url")
    assert configured_url is not None
    assert configured_url.startswith("sqlite:///")
    assert "@" not in configured_url


def test_duplicate_chapter_number_in_same_work_is_rejected(migrated_database):
    _, _, engine = migrated_database
    with Session(engine) as session:
        work = Work(title="唯一性测试作品")
        session.add(work)
        session.flush()
        session.add_all(
            [
                Chapter(work_id=work.id, chapter_no=1, title="第一回", content="正文一"),
                Chapter(work_id=work.id, chapter_no=1, title="重复第一回", content="正文二"),
            ]
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_duplicate_work_source_url_is_rejected(migrated_database):
    _, _, engine = migrated_database
    duplicated_url = "https://example.org/public-domain/duplicated-source"
    with Session(engine) as session:
        session.add_all(
            [
                Work(title="第一次创建", source_url=duplicated_url),
                Work(title="重复来源", source_url=duplicated_url),
            ]
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_same_chapter_number_can_exist_in_different_works(migrated_database):
    _, _, engine = migrated_database
    with Session(engine) as session:
        first = Work(title="作品甲")
        second = Work(title="作品乙")
        session.add_all([first, second])
        session.flush()
        session.add_all(
            [
                Chapter(work_id=first.id, chapter_no=1, content="甲的第一章"),
                Chapter(work_id=second.id, chapter_no=1, content="乙的第一章"),
            ]
        )
        session.commit()

        rows = session.scalars(select(Chapter).where(Chapter.chapter_no == 1)).all()
        assert {row.work_id for row in rows} == {first.id, second.id}
