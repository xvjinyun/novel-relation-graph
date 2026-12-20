from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import Base

BACKEND_ROOT = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"


def sqlite_url(path: Path) -> str:
    """Build an absolute SQLite URL that also works on Windows."""

    return f"sqlite:///{path.as_posix()}"


@pytest.fixture()
def migrated_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Config, str, Engine]]:
    """Run the real Alembic upgrade against a fresh SQLite database."""

    url = sqlite_url(tmp_path / "migrated.db")
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    engine = create_engine(url)
    try:
        yield config, url, engine
    finally:
        engine.dispose()


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        yield db
        db.rollback()
    Base.metadata.drop_all(engine)
    engine.dispose()
