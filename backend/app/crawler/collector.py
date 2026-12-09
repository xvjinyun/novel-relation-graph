from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from app.crawler.adapters import ChapterRef, SiteAdapter, WorkRef
from app.crawler.fetch import Fetcher
from app.crawler.store import (
    ADDED,
    SKIPPED,
    UPDATED,
    ChapterStore,
    CrawlRecordStore,
    CrawlRunStore,
)
from app.crawler.transport import CrawlerError, FetchError, RobotsDenied


@dataclass
class CrawlStats:
    """一次采集任务的统计结果。"""

    works: int = 0
    works_failed: int = 0
    chapters_added: int = 0
    chapters_updated: int = 0
    chapters_skipped: int = 0
    chapters_failed: int = 0
    failures: list[str] = field(default_factory=list)

    @property
    def chapters_seen(self) -> int:
        return (
            self.chapters_added
            + self.chapters_updated
            + self.chapters_skipped
            + self.chapters_failed
        )

    def as_dict(self) -> dict[str, int]:
        return {
            "works": self.works,
            "works_failed": self.works_failed,
            "chapters_added": self.chapters_added,
            "chapters_updated": self.chapters_updated,
            "chapters_skipped": self.chapters_skipped,
            "chapters_failed": self.chapters_failed,
        }


class SiteUnreachable(CrawlerError):
    """站点目录页不可达，采集任务应以非零状态结束。"""

    def __init__(self, message: str) -> None:
        super().__init__(f"站点不可达：{message}")


ProgressHook = Callable[[int, int, ChapterRef], None]


class Collector:
    """采集编排：目录页 → 作品 → 章节列表 → 逐章抓取清洗入库。

    - 单章失败只记录错误并继续后续章节；目录页不可达则抛 SiteUnreachable。
    - 接入 CrawlRecordStore 后按 URL 指纹增量抓取：已采章节直接跳过。
    - force=True 时忽略指纹并覆盖已入库章节内容。
    """

    def __init__(
        self,
        fetcher: Fetcher,
        adapter: SiteAdapter,
        store: ChapterStore,
        *,
        records: CrawlRecordStore | None = None,
        runs: CrawlRunStore | None = None,
        force: bool = False,
        site_name: str | None = None,
        logger: logging.Logger | None = None,
        progress: ProgressHook | None = None,
        progress_every: int = 20,
    ) -> None:
        self._fetcher = fetcher
        self._adapter = adapter
        self._store = store
        self._records = records
        self._runs = runs
        self._force = force
        self._site_name = site_name or getattr(adapter, "name", "site")
        self._logger = logger or logging.getLogger(__name__)
        self._progress = progress
        self._progress_every = max(1, progress_every)

    def collect(
        self, *, limit: int | None = None, only_url: str | None = None, force: bool | None = None
    ) -> CrawlStats:
        force = self._force if force is None else force
        stats = CrawlStats()
        run_id = self._runs.start(self._site_name) if self._runs is not None else None
        try:
            works = self._adapter.list_works(self._fetcher)
        except (FetchError, RobotsDenied) as exc:
            self._logger.error("读取作品目录失败：%s", exc)
            if self._runs is not None and run_id is not None:
                self._runs.finish(run_id, stats.as_dict(), status="failed")
            raise SiteUnreachable(str(exc)) from exc
        if only_url:
            works = [work for work in works if work.url == only_url]
        if limit is not None:
            works = works[:limit]
        self._logger.info("目录页解析到 %s 部作品", len(works))
        for work in works:
            stats.works += 1
            self._collect_work(work, stats, force=force)
        if self._runs is not None and run_id is not None:
            self._runs.finish(run_id, stats.as_dict())
        return stats

    def _collect_work(self, work: WorkRef, stats: CrawlStats, *, force: bool = False) -> None:
        work_id = self._store.save_work(work)
        try:
            chapters = self._adapter.list_chapters(self._fetcher, work)
        except (FetchError, RobotsDenied) as exc:
            stats.works_failed += 1
            stats.failures.append(f"{work.title}: 章节列表获取失败（{exc}）")
            self._logger.error("作品《%s》章节列表获取失败：%s", work.title, exc)
            return
        total = len(chapters)
        for done, ref in enumerate(chapters, start=1):
            self._collect_chapter(work, work_id, ref, stats, force=force)
            if self._progress is not None:
                self._progress(done, total, ref)
            elif done % self._progress_every == 0:
                self._logger.info("《%s》进度 %s/%s", work.title, done, total)

    def _collect_chapter(
        self,
        work: WorkRef,
        work_id: int,
        ref: ChapterRef,
        stats: CrawlStats,
        *,
        force: bool = False,
    ) -> None:
        if self._records is not None and not force and self._records.seen(ref.url):
            stats.chapters_skipped += 1
            self._logger.debug("命中采集指纹，跳过：%s", ref.url)
            return
        try:
            content = self._adapter.fetch_chapter(self._fetcher, ref)
        except (FetchError, RobotsDenied) as exc:
            stats.chapters_failed += 1
            stats.failures.append(f"{work.title} 第{ref.chapter_no}章：{exc}")
            self._logger.error(
                "《%s》第 %s 章抓取失败，已重试至上限，继续后续章节：%s",
                work.title,
                ref.chapter_no,
                exc,
            )
            return
        if not content.ok:
            stats.chapters_failed += 1
            stats.failures.append(f"{work.title} 第{ref.chapter_no}章：{content.reason}")
            self._logger.warning(
                "《%s》第 %s 章正文无效（%s），已跳过", work.title, ref.chapter_no, content.reason
            )
            return

        outcome = self._store.save_chapter(work_id, ref, content, force=force)
        if outcome == ADDED:
            stats.chapters_added += 1
        elif outcome == UPDATED:
            stats.chapters_updated += 1
        else:
            stats.chapters_skipped += 1
        if self._records is not None and outcome != SKIPPED:
            self._records.mark(ref.url, work_id=work_id)

    def close(self) -> None:
        self._fetcher.close()
