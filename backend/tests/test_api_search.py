"""POST /api/search 集成测试：ES 分页高亮、参数校验、MySQL/SQLite LIKE 降级（#14）。"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import create_app
from app.api.retrieval import (
    DbLikeRetriever,
    ElasticsearchRetriever,
    SearchService,
    build_highlight,
)
from app.api.settings import AppSettings
from app.db import init_db, make_session_factory
from app.models.entities import Chapter, Work

Db = tuple[sessionmaker[Session], int, int]


@pytest.fixture()
def db() -> Db:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        first = Work(title="红楼梦（检索测试）", author="曹雪芹")
        second = Work(title="另一部作品")
        session.add_all([first, second])
        session.flush()
        session.add_all(
            [
                Chapter(
                    work_id=first.id,
                    chapter_no=1,
                    title="第一回 初见",
                    content="宝玉与黛玉初见，黛玉心中惊讶。",
                ),
                Chapter(
                    work_id=first.id,
                    chapter_no=2,
                    title="第二回 劝学",
                    content="宝钗劝宝玉读书，宝玉不悦。",
                ),
                Chapter(
                    work_id=first.id,
                    chapter_no=3,
                    title="第三回 葬花",
                    content="黛玉葬花，宝玉旁观。",
                ),
                Chapter(
                    work_id=second.id,
                    chapter_no=1,
                    title="外传第一回",
                    content="黛玉出现在另一部作品中。",
                ),
            ]
        )
        session.commit()
        ids = (first.id, second.id)
    try:
        yield factory, ids[0], ids[1]
    finally:
        engine.dispose()


def _client(db: Db, service: SearchService) -> TestClient:
    factory, _, _ = db
    app = create_app(
        AppSettings(database_url="sqlite://"),
        engine=factory.kw["bind"],
        search_api_service=service,
    )
    return TestClient(app)


def _es_service(handler) -> tuple[SearchService, httpx.Client]:
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    retriever = ElasticsearchRetriever(
        "http://es.test:9200",
        "novel_chapters",
        http_client=http_client,
        fallback=DbLikeRetriever(),
    )
    return SearchService(retriever, source="es"), http_client


def test_es_search_returns_paginated_highlights_and_total(db):
    _, work_id, _ = db
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        assert request.url.path == "/novel_chapters/_search"
        return httpx.Response(
            200,
            json={
                "hits": {
                    "total": {"value": 5, "relation": "eq"},
                    "hits": [
                        {
                            "_score": 7.5,
                            "_source": {
                                "work_id": work_id,
                                "chapter_id": 13,
                                "chapter_no": 3,
                                "title": "第三回 葬花",
                                "content": "黛玉葬花，宝玉旁观。",
                            },
                            "highlight": {"content": ["<em>黛玉</em>葬花，宝玉旁观。"]},
                        },
                        {
                            "_score": 4.2,
                            "_source": {
                                "work_id": work_id,
                                "chapter_id": 11,
                                "chapter_no": 1,
                                "title": "第一回 初见",
                                "content": "宝玉与黛玉初见。",
                            },
                            "highlight": {"content": ["宝玉与<em>黛玉</em>初见。"]},
                        },
                    ],
                }
            },
        )

    service, http_client = _es_service(handler)
    try:
        with _client(db, service) as client:
            response = client.post(
                "/api/search",
                json={"query": "  黛玉 ", "work_id": work_id, "page": 2, "page_size": 2},
            )
            assert "/api/search" in client.get("/openapi.json").json()["paths"]
    finally:
        http_client.close()

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "黛玉"
    assert (body["source"], body["degraded"]) == ("es", False)
    assert (body["page"], body["page_size"], body["total"]) == (2, 2, 5)
    assert [
        (item["work_id"], item["chapter_id"], item["chapter_no"]) for item in body["items"]
    ] == [
        (work_id, 13, 3),
        (work_id, 11, 1),
    ]
    assert body["items"][0]["snippet"] == "<em>黛玉</em>葬花，宝玉旁观。"
    assert [item["score"] for item in body["items"]] == [8, 4]
    query = captured[0]
    assert (query["from"], query["size"], query["track_total_hits"]) == (2, 2, True)
    assert query["query"]["bool"]["filter"] == [{"term": {"work_id": work_id}}]
    assert query["query"]["bool"]["must"][0]["multi_match"]["query"] == "黛玉"


def test_keyword_alias_searches_all_works_and_empty_result_is_200(db):
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"hits": {"total": {"value": 0}, "hits": []}})

    service, http_client = _es_service(handler)
    try:
        with _client(db, service) as client:
            response = client.post("/api/search", json={"keyword": "  葬花 ", "page_size": 5})
    finally:
        http_client.close()
    assert response.status_code == 200
    assert response.json() == {
        "query": "葬花",
        "work_id": None,
        "source": "es",
        "degraded": False,
        "page": 1,
        "page_size": 5,
        "total": 0,
        "items": [],
    }
    assert captured[0]["from"] == 0 and captured[0]["size"] == 5
    assert "filter" not in captured[0]["query"]["bool"]
    assert captured[0]["query"]["bool"]["must"][0]["multi_match"]["query"] == "葬花"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"query": "   "},
        {"keyword": ""},
        {"query": "宝" * 201},
        {"keyword": "宝" * 201},
        {"query": "宝", "work_id": 0},
        {"query": "宝", "page": 0},
        {"query": "宝", "page_size": 0},
        {"query": "宝", "page_size": 51},
        {"query": "宝", "page": "not-an-int"},
    ],
)
def test_invalid_search_arguments_return_structured_400(db, payload):
    def should_not_be_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError("参数校验失败时不应调用 Elasticsearch")

    service, http_client = _es_service(should_not_be_called)
    try:
        with _client(db, service) as client:
            response = client.post("/api/search", json=payload)
    finally:
        http_client.close()
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_ARGUMENT"


def test_unknown_work_filter_returns_404_without_calling_es(db):
    def should_not_be_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError("作品不存在时不应调用 Elasticsearch")

    service, http_client = _es_service(should_not_be_called)
    try:
        with _client(db, service) as client:
            response = client.post("/api/search", json={"query": "黛玉", "work_id": 999999})
    finally:
        http_client.close()
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"


def test_es_outage_falls_back_to_sql_like_with_highlight_and_degraded_flag(db):
    _, work_id, other_id = db

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("es down", request=request)

    service, http_client = _es_service(handler)
    try:
        with _client(db, service) as client:
            response = client.post("/api/search", json={"query": "黛玉", "page_size": 10})
    finally:
        http_client.close()

    assert response.status_code == 200
    body = response.json()
    assert (body["source"], body["degraded"], body["total"]) == ("db", True, 3)
    assert [(i["work_id"], i["chapter_no"], i["score"]) for i in body["items"]] == [
        (work_id, 1, 2),
        (work_id, 3, 1),
        (other_id, 1, 1),
    ]
    assert "<em>黛玉</em>" in body["items"][0]["snippet"]
    assert body["items"][0]["chapter_id"] is not None
    assert body["items"][0]["chapter_title"] == "第一回 初见"


def test_db_like_normal_path_supports_scope_pagination_and_keyword_alias(db):
    _, work_id, _ = db
    service = SearchService(DbLikeRetriever(), source="db")
    with _client(db, service) as client:
        first = client.post(
            "/api/search",
            json={"keyword": "黛玉", "work_id": work_id, "page": 1, "page_size": 1},
        ).json()
        second = client.post(
            "/api/search",
            json={"query": "黛玉", "work_id": work_id, "page": 2, "page_size": 1},
        ).json()
    assert (first["source"], first["degraded"], first["total"]) == ("db", False, 2)
    assert [item["chapter_no"] for item in first["items"]] == [1]
    assert first["items"][0]["score"] == 2
    assert second["total"] == 2 and [item["chapter_no"] for item in second["items"]] == [3]


def test_like_fallback_escapes_wildcards_and_highlight_escapes_html(db):
    service = SearchService(DbLikeRetriever(), source="db")
    with _client(db, service) as client:
        wildcard = client.post("/api/search", json={"query": "%"}).json()
    assert wildcard["items"] == [] and wildcard["total"] == 0
    snippet = build_highlight("前文<script>alert(1)</script>关键字后文", "关键字")
    assert "<script>" not in snippet
    assert "&lt;script&gt;" in snippet
    assert "<em>关键字</em>" in snippet
