from __future__ import annotations

from sqlalchemy import select

from app.crawler.adapters import ChapterRef, WorkRef
from app.crawler.extract import ExtractedContent
from app.crawler.store import (
    ADDED,
    SKIPPED,
    UPDATED,
    CrawlRecordStore,
    CrawlRunStore,
    SqlChapterStore,
)
from app.models.entities import Chapter, CrawlRun


def make_content(text: str = "正文" * 30) -> ExtractedContent:
    return ExtractedContent(ok=True, title="第一回", text=text, length=len(text))


def test_duplicate_chapter_is_skipped_unless_forced(session):
    store = SqlChapterStore(session)
    work_id = store.save_work(WorkRef(title="红楼梦", url="https://a.test/book/1"))
    ref = ChapterRef(chapter_no=1, title="第一回", url="https://a.test/book/1/1.html")

    assert store.save_chapter(work_id, ref, make_content("旧正文")) == ADDED
    assert store.save_chapter(work_id, ref, make_content("新正文")) == SKIPPED
    assert store.save_chapter(work_id, ref, make_content("新正文"), force=True) == UPDATED

    chapter = session.scalar(select(Chapter).where(Chapter.work_id == work_id))
    assert chapter is not None
    assert chapter.content == "新正文"
    assert len(session.scalars(select(Chapter)).all()) == 1


def test_crawl_record_tracks_seen_urls(session):
    records = CrawlRecordStore(session)
    url = "https://a.test/book/1/1.html?utm_source=x"

    assert records.seen(url) is False
    records.mark(url)
    session.commit()

    assert records.seen("https://a.test/book/1/1.html") is True
    assert records.count() == 1

    records.mark("https://a.test/book/1/1.html")
    session.commit()
    assert records.count() == 1


def test_crawl_run_records_stats(session):
    runs = CrawlRunStore(session)
    run_id = runs.start("example")
    runs.finish(run_id, {"chapters_added": 3, "chapters_skipped": 1})
    session.commit()

    run = session.get(CrawlRun, run_id)
    assert run is not None
    assert run.status == "ok"
    assert run.stats["chapters_added"] == 3
    assert run.finished_at is not None


def test_missing_crawl_run_is_ignored(session):
    CrawlRunStore(session).finish(999, {"chapters_added": 1})
