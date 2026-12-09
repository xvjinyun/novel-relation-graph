from __future__ import annotations

import json

from sqlalchemy import func, select

from app.crawler.cli import EXIT_OK, EXIT_UNREACHABLE, build_parser, run
from app.db import make_engine, make_session_factory
from app.models.entities import Chapter, Work
from fakes import site_config_dict, site_transport


def write_config(tmp_path, name: str = "example"):
    path = tmp_path / "sites.json"
    path.write_text(
        json.dumps({"sites": [site_config_dict(name=name)]}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def make_args(tmp_path, *, site: str = "example", limit: str | None = "1"):
    config = write_config(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'crawl.db').as_posix()}"
    argv = ["--site", site, "--config", str(config), "--db", db_url]
    if limit is not None:
        argv += ["--limit", limit]
    return build_parser().parse_args(argv), db_url


def test_run_collects_into_sqlite(tmp_path, capsys):
    args, db_url = make_args(tmp_path)

    code, stats = run(args, transport=site_transport())

    assert code == EXIT_OK
    assert stats is not None and stats.chapters_added == 3
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["chapters_added"] == 3

    engine = make_engine(db_url)
    try:
        with make_session_factory(engine)() as session:
            assert session.scalar(select(func.count()).select_from(Chapter)) == 3
            assert session.scalar(select(func.count()).select_from(Work)) == 1
    finally:
        engine.dispose()


def test_second_run_skips_existing_chapters(tmp_path):
    args, db_url = make_args(tmp_path)

    run(args, transport=site_transport())
    code, stats = run(args, transport=site_transport())

    assert code == EXIT_OK
    assert stats is not None
    assert stats.chapters_skipped == 3
    assert stats.chapters_added == 0

    engine = make_engine(db_url)
    try:
        with make_session_factory(engine)() as session:
            assert session.scalar(select(func.count()).select_from(Chapter)) == 3
    finally:
        engine.dispose()


def test_unreachable_site_returns_non_zero(tmp_path):
    args, _ = make_args(tmp_path)
    transport = site_transport()
    transport.fail("https://example.org/books")

    code, stats = run(args, transport=transport)

    assert code == EXIT_UNREACHABLE
    assert stats is None


def test_unknown_site_returns_non_zero(tmp_path):
    args, _ = make_args(tmp_path, site="missing")

    code, stats = run(args, transport=site_transport())

    assert code == EXIT_UNREACHABLE
    assert stats is None
