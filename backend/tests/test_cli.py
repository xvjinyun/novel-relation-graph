from __future__ import annotations

import json

from sqlalchemy import func, select

from app.crawler.cli import EXIT_OK, EXIT_UNREACHABLE, build_parser, run
from app.db import make_engine, make_session_factory
from app.models.entities import Chapter, CrawlRun, Work
from fakes import fixture, site_config_dict, site_transport

CHAPTER_4 = "https://example.org/book/1/chapter/4.html"


def write_config(tmp_path, name: str = "example"):
    path = tmp_path / "sites.json"
    path.write_text(
        json.dumps({"sites": [site_config_dict(name=name)]}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def make_args(tmp_path, *, site: str = "example", limit: str | None = "1", force: bool = False):
    config = write_config(tmp_path)
    db_url = f"sqlite:///{(tmp_path / 'crawl.db').as_posix()}"
    argv = ["--site", site, "--config", str(config), "--db", db_url]
    if limit is not None:
        argv += ["--limit", limit]
    if force:
        argv.append("--force")
    return build_parser().parse_args(argv), db_url


def count_rows(db_url, model):
    engine = make_engine(db_url)
    try:
        with make_session_factory(engine)() as session:
            return session.scalar(select(func.count()).select_from(model))
    finally:
        engine.dispose()


def test_run_collects_into_sqlite(tmp_path, capsys):
    args, db_url = make_args(tmp_path)

    code, stats = run(args, transport=site_transport())

    assert code == EXIT_OK
    assert stats is not None and stats.chapters_added == 3
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["chapters_added"] == 3
    assert count_rows(db_url, Chapter) == 3
    assert count_rows(db_url, Work) == 1
    assert count_rows(db_url, CrawlRun) == 1


def test_second_run_skips_chapters_without_refetching(tmp_path):
    args, db_url = make_args(tmp_path)
    transport = site_transport()

    run(args, transport=transport)
    code, stats = run(args, transport=transport)

    assert code == EXIT_OK
    assert stats is not None
    assert stats.chapters_skipped == 3
    assert stats.chapters_added == 0
    for number in (1, 2, 3):
        url = f"https://example.org/book/1/chapter/{number}.html"
        assert transport.requested(url) == 1
    assert count_rows(db_url, Chapter) == 3


def test_new_chapter_is_the_only_one_collected(tmp_path):
    args, db_url = make_args(tmp_path)
    run(args, transport=site_transport())

    transport = site_transport()
    transport.route("https://example.org/book/1", text=fixture("work-1-extra.html"))
    transport.route(CHAPTER_4, text=fixture("chapter-4.html"))
    code, stats = run(args, transport=transport)

    assert code == EXIT_OK
    assert stats is not None
    assert stats.chapters_added == 1
    assert stats.chapters_skipped == 3
    assert transport.requested(CHAPTER_4) == 1
    assert count_rows(db_url, Chapter) == 4


def test_force_recrawls_and_updates_existing_chapters(tmp_path):
    args, db_url = make_args(tmp_path)
    run(args, transport=site_transport())

    engine = make_engine(db_url)
    try:
        with make_session_factory(engine)() as session:
            for chapter in session.scalars(select(Chapter)).all():
                chapter.content = "陈旧内容"
            session.commit()
    finally:
        engine.dispose()

    force_args, _ = make_args(tmp_path, force=True)
    code, stats = run(force_args, transport=site_transport())

    assert code == EXIT_OK
    assert stats is not None
    assert stats.chapters_updated == 3
    engine = make_engine(db_url)
    try:
        with make_session_factory(engine)() as session:
            contents = [chapter.content for chapter in session.scalars(select(Chapter)).all()]
    finally:
        engine.dispose()
    assert contents and all("陈旧内容" not in content for content in contents)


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
