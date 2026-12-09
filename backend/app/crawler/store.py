from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crawler.adapters import ChapterRef, WorkRef
from app.crawler.dedupe import url_fingerprint
from app.crawler.extract import ExtractedContent
from app.models.entities import Chapter, CrawlRecord, CrawlRun, Work

ADDED = "added"
UPDATED = "updated"
SKIPPED = "skipped"


class ChapterStore(Protocol):
    """采集结果的落库契约，便于用内存实现做测试。"""

    def save_work(self, ref: WorkRef) -> int: ...

    def save_chapter(
        self, work_id: int, ref: ChapterRef, content: ExtractedContent, *, force: bool = False
    ) -> str: ...


class SqlChapterStore:
    """基于 SQLAlchemy 的落库实现，返回 added / updated / skipped。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def save_work(self, ref: WorkRef) -> int:
        existing = None
        if ref.url:
            existing = self._session.scalar(select(Work).where(Work.source_url == ref.url))
        if existing is None:
            existing = self._session.scalar(select(Work).where(Work.title == ref.title))
        if existing is None:
            existing = Work(title=ref.title, author=ref.author, source_url=ref.url or None)
            self._session.add(existing)
            self._session.flush()
        return existing.id

    def save_chapter(
        self, work_id: int, ref: ChapterRef, content: ExtractedContent, *, force: bool = False
    ) -> str:
        existing = self._session.scalar(
            select(Chapter).where(
                Chapter.work_id == work_id, Chapter.chapter_no == ref.chapter_no
            )
        )
        if existing is None:
            self._session.add(
                Chapter(
                    work_id=work_id,
                    chapter_no=ref.chapter_no,
                    title=content.title or ref.title,
                    content=content.text,
                )
            )
            self._session.flush()
            return ADDED
        if not force:
            return SKIPPED
        existing.title = content.title or ref.title
        existing.content = content.text
        self._session.flush()
        return UPDATED


class CrawlRecordStore:
    """URL 指纹去重表，命中说明该章节已采集过。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def seen(self, url: str) -> bool:
        fingerprint = url_fingerprint(url)
        return (
            self._session.scalar(
                select(CrawlRecord.id).where(CrawlRecord.url_fingerprint == fingerprint)
            )
            is not None
        )

    def mark(self, url: str, *, work_id: int | None = None, status: str = "ok") -> None:
        fingerprint = url_fingerprint(url)
        existing = self._session.scalar(
            select(CrawlRecord).where(CrawlRecord.url_fingerprint == fingerprint)
        )
        if existing is None:
            self._session.add(
                CrawlRecord(
                    url_fingerprint=fingerprint,
                    url=url,
                    work_id=work_id,
                    status=status,
                )
            )
        else:
            existing.status = status
            existing.crawled_at = datetime.now(UTC)
        self._session.flush()

    def count(self) -> int:
        return len(self._session.scalars(select(CrawlRecord.id)).all())


class CrawlRunStore:
    """采集任务记录，保存本次新增 / 跳过 / 失败统计。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def start(self, site: str) -> int:
        run = CrawlRun(site=site, status="running", stats={})
        self._session.add(run)
        self._session.flush()
        return run.id

    def finish(self, run_id: int, stats: dict[str, int], *, status: str = "ok") -> None:
        run = self._session.get(CrawlRun, run_id)
        if run is None:
            return
        run.stats = dict(stats)
        run.status = status
        run.finished_at = datetime.now(UTC)
        self._session.flush()
