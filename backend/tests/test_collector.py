from __future__ import annotations

import pytest

from app.crawler.adapters import ChapterRef, create_adapter
from app.crawler.collector import Collector, SiteUnreachable
from app.crawler.transport import FetchError
from fakes import MemoryStore, example_site_config, make_fetcher, site_transport

CATALOG = "https://example.org/books"
CHAPTER_2 = "https://example.org/book/1/chapter/2.html"


def build_collector(transport, **config_overrides):
    adapter = create_adapter(example_site_config(**config_overrides))
    store = MemoryStore()
    return Collector(make_fetcher(transport), adapter, store), store


def test_collects_all_chapters_in_order_without_gaps():
    collector, store = build_collector(site_transport())

    stats = collector.collect(limit=1)

    assert stats.chapters_added == 3
    assert stats.chapters_failed == 0
    assert store.chapter_numbers == [1, 2, 3]
    assert store.works[0].title == "红楼梦"


def test_failed_chapter_is_retried_three_times_then_skipped():
    transport = site_transport()
    transport.sequence(
        CHAPTER_2,
        FetchError(CHAPTER_2, "HTTP 502"),
        FetchError(CHAPTER_2, "HTTP 502"),
        FetchError(CHAPTER_2, "HTTP 502"),
    )
    collector, store = build_collector(transport)

    stats = collector.collect(limit=1)

    assert transport.requested(CHAPTER_2) == 3
    assert stats.chapters_added == 2
    assert stats.chapters_failed == 1
    assert store.chapter_numbers == [1, 3]
    assert stats.failures and "第2章" in stats.failures[0]


def test_unreachable_catalog_raises_site_unreachable():
    transport = site_transport()
    transport.fail(CATALOG)
    collector, _ = build_collector(transport)

    with pytest.raises(SiteUnreachable):
        collector.collect()


def test_robots_disallowed_catalog_raises_site_unreachable():
    transport = site_transport()
    transport.robots_text = "User-agent: *\nDisallow: /books"
    collector, _ = build_collector(transport)

    with pytest.raises(SiteUnreachable):
        collector.collect()


def test_limit_and_only_url_filter_works():
    collector, store = build_collector(site_transport())

    stats = collector.collect(only_url="https://example.org/book/2")

    assert stats.works == 1
    assert len(store.works) == 1
    assert stats.chapters_added == 3


def test_progress_hook_reports_every_chapter():
    calls: list[tuple[int, int, ChapterRef]] = []
    transport = site_transport()
    collector = Collector(
        make_fetcher(transport),
        create_adapter(example_site_config()),
        MemoryStore(),
        progress=lambda done, total, ref: calls.append((done, total, ref)),
    )

    collector.collect(limit=1)

    assert [(done, total) for done, total, _ in calls] == [(1, 3), (2, 3), (3, 3)]
    assert calls[-1][2].chapter_no == 3


def test_invalid_content_counts_as_failure():
    collector, store = build_collector(site_transport(), min_content_chars=5000)

    stats = collector.collect(limit=1)

    assert stats.chapters_added == 0
    assert stats.chapters_failed == 3
    assert store.chapter_numbers == []
