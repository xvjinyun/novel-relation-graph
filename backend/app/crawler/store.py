from __future__ import annotations

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crawler.adapters import ChapterRef, WorkRef
from app.crawler.extract import ExtractedContent
from app.models.entities import Chapter, Work


class ChapterStore(Protocol):
    """采集结果的落库契约，便于用内存实现做测试。"""

    def save_work(self, ref: WorkRef) -> int: ...

    def save_chapter(self, work_id: int, ref: ChapterRef, content: ExtractedContent) -> bool: ...


class SqlChapterStore:
    """基于 SQLAlchemy 的落库实现；章节已存在时返回 False。"""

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

    def save_chapter(self, work_id: int, ref: ChapterRef, content: ExtractedContent) -> bool:
        existing = self._session.scalar(
            select(Chapter).where(
                Chapter.work_id == work_id, Chapter.chapter_no == ref.chapter_no
            )
        )
        if existing is not None:
            return False
        self._session.add(
            Chapter(
                work_id=work_id,
                chapter_no=ref.chapter_no,
                title=content.title or ref.title,
                content=content.text,
            )
        )
        self._session.flush()
        return True
