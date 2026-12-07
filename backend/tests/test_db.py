from __future__ import annotations

from sqlalchemy import inspect

from app.db import init_db, make_engine, make_session_factory


def test_init_db_creates_all_tables():
    engine = make_engine("sqlite://")
    init_db(engine)
    tables = set(inspect(engine).get_table_names())
    assert {
        "work",
        "chapter",
        "character",
        "character_alias",
        "relation",
        "sentiment",
    } <= tables
    engine.dispose()


def test_session_factory_binds_engine():
    engine = make_engine("sqlite://")
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        assert session.bind is engine
    engine.dispose()
