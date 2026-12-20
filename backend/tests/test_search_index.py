"""Elasticsearch 索引配置、章节写入同步与重建测试（#14，全程 MockTransport）。"""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from sqlalchemy import select

from app.crawler.adapters import ChapterRef, WorkRef
from app.crawler.extract import ExtractedContent
from app.crawler.store import ADDED, SKIPPED, UPDATED, SqlChapterStore
from app.models.entities import Chapter, Work
from app.search_index import (
    INDEX_BODY,
    ElasticsearchIndexer,
    SearchIndexError,
    chapter_document,
)


class FakeElasticsearch:
    def __init__(self) -> None:
        self.exists = False
        self.docs: dict[str, dict] = {}
        self.requests: list[tuple[str, str, dict, dict | None]] = []
        self.fail_put = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.path, dict(request.url.params), body))
        if request.method == "HEAD":
            return httpx.Response(200 if self.exists else 404)
        if request.method == "PUT" and request.url.path == "/novel_chapters":
            self.exists = True
            return httpx.Response(200, json={"acknowledged": True})
        if request.method == "PUT" and "/_doc/" in request.url.path:
            if self.fail_put:
                return httpx.Response(500, text="engine exploded")
            doc_id = request.url.path.rsplit("/", 1)[-1]
            self.docs[doc_id] = body or {}
            return httpx.Response(201, json={"result": "created", "_id": doc_id})
        return httpx.Response(500, text="unexpected request")


def make_indexer(fake: FakeElasticsearch) -> tuple[ElasticsearchIndexer, httpx.Client]:
    client = httpx.Client(transport=httpx.MockTransport(fake.handler))
    return ElasticsearchIndexer("http://es:9200/", http_client=client), client


def test_ensure_index_creates_smartcn_mapping_once():
    fake = FakeElasticsearch()
    indexer, client = make_indexer(fake)
    try:
        assert indexer.ensure_index() is True
        assert indexer.ensure_index() is False
    finally:
        client.close()

    assert [row[0] for row in fake.requests] == ["HEAD", "PUT"]
    assert fake.requests[1][1] == "/novel_chapters"
    assert fake.requests[1][3] == INDEX_BODY
    assert INDEX_BODY["mappings"]["properties"]["content"]["analyzer"] == "smartcn"
    assert "title" in INDEX_BODY["mappings"]["properties"]
    assert fake.exists is True


def test_index_chapter_creates_index_then_upserts_same_document_with_latest_content():
    fake = FakeElasticsearch()
    indexer, client = make_indexer(fake)
    chapter = Chapter(id=7, work_id=2, chapter_no=3, title="第三回", content="旧正文")
    try:
        indexer.index_chapter(chapter)
        chapter.content = "新正文"
        chapter.title = "第三回 新标题"
        indexer.index_chapter(chapter)
    finally:
        client.close()

    assert [row[0] for row in fake.requests] == ["HEAD", "PUT", "PUT", "PUT"]
    assert fake.requests[2][1:] == (
        "/novel_chapters/_doc/7",
        {"refresh": "wait_for"},
        {
            "work_id": 2,
            "chapter_id": 7,
            "chapter_no": 3,
            "title": "第三回",
            "content": "旧正文",
        },
    )
    assert len(fake.docs) == 1
    assert fake.docs["7"]["content"] == "新正文"
    assert fake.docs["7"]["title"] == "第三回 新标题"
    assert chapter_document(chapter) == fake.docs["7"]


def test_index_failure_is_reported_as_search_index_error():
    fake = FakeElasticsearch()
    fake.exists = True
    fake.fail_put = True
    indexer, client = make_indexer(fake)
    try:
        with pytest.raises(SearchIndexError, match="HTTP 500"):
            indexer.index_chapter(
                Chapter(id=1, work_id=1, chapter_no=1, title="一", content="正文")
            )
    finally:
        client.close()


def test_from_env_returns_none_without_host_and_configures_url_index():
    assert ElasticsearchIndexer.from_env({}) is None
    indexer = ElasticsearchIndexer.from_env(
        {"ES_HOST": "es.internal", "ES_PORT": "9201", "ES_SCHEME": "https", "ES_INDEX": "books"}
    )
    assert indexer is not None
    try:
        assert indexer.base_url == "https://es.internal:9201"
        assert indexer.index == "books"
    finally:
        indexer.close()


def test_reindex_rebuilds_three_chapters_and_can_scope_one_work(session):
    first = Work(title="甲")
    second = Work(title="乙")
    session.add_all([first, second])
    session.flush()
    for number in (1, 2, 3):
        session.add(
            Chapter(
                work_id=first.id, chapter_no=number, title=f"甲{number}", content=f"正文{number}"
            )
        )
    session.add(Chapter(work_id=second.id, chapter_no=1, title="乙1", content="另一部"))
    session.commit()
    fake = FakeElasticsearch()
    indexer, client = make_indexer(fake)
    try:
        assert indexer.reindex_chapters(session, work_id=first.id) == 3
        assert len(fake.docs) == 3
        assert {doc["work_id"] for doc in fake.docs.values()} == {first.id}
        assert sorted(doc["chapter_no"] for doc in fake.docs.values()) == [1, 2, 3]
        assert indexer.reindex_chapters(session) == 4
        assert len(fake.docs) == 4
    finally:
        client.close()


class RecordingIndexer:
    def __init__(self, *, broken: bool = False) -> None:
        self.broken = broken
        self.calls: list[tuple[int, int, str]] = []

    def index_chapter(self, chapter: Chapter) -> None:
        self.calls.append((chapter.id, chapter.chapter_no, chapter.content))
        if self.broken:
            raise SearchIndexError("down")


def test_chapter_store_syncs_only_added_and_force_updated_rows(session):
    indexer = RecordingIndexer()
    store = SqlChapterStore(session, indexer=indexer)
    work_id = store.save_work(WorkRef(title="红楼梦", url="https://a.test/book/1"))
    ref = ChapterRef(chapter_no=1, title="第一回", url="https://a.test/book/1/1.html")
    old = ExtractedContent(ok=True, title="第一回", text="旧正文", length=3)
    new = ExtractedContent(ok=True, title="第一回 更新", text="新正文", length=3)

    assert store.save_chapter(work_id, ref, old) == ADDED
    assert store.save_chapter(work_id, ref, new) == SKIPPED
    assert len(indexer.calls) == 1 and indexer.calls[0][2] == "旧正文"
    assert store.save_chapter(work_id, ref, new, force=True) == UPDATED
    assert len(indexer.calls) == 2
    assert indexer.calls[-1][0] == indexer.calls[0][0]
    assert indexer.calls[-1][2] == "新正文"
    session.commit()
    row = session.scalar(select(Chapter).where(Chapter.work_id == work_id))
    assert row is not None and row.content == "新正文"


def test_index_outage_does_not_lose_crawled_chapter_and_logs_warning(session, caplog):
    store = SqlChapterStore(session, indexer=RecordingIndexer(broken=True))
    work_id = store.save_work(WorkRef(title="作品", url=None))
    ref = ChapterRef(chapter_no=1, title="第一回", url="https://a.test/1")
    content = ExtractedContent(ok=True, title="第一回", text="仍应落库", length=4)
    with caplog.at_level(logging.WARNING):
        assert store.save_chapter(work_id, ref, content) == ADDED
    assert "同步 Elasticsearch 失败" in caplog.text
    assert session.scalar(select(Chapter.content).where(Chapter.work_id == work_id)) == "仍应落库"
