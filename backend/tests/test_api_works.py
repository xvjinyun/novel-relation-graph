"""作品与章节 REST 接口集成测试（#12）。"""

from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.models.entities import (
    Chapter,
    Character,
    Relation,
    Sentiment,
    Work,
)
from app.task_queue import CrawlTaskQueue


@pytest.fixture()
def api() -> tuple[TestClient, sessionmaker[Session], CrawlTaskQueue]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    queue = CrawlTaskQueue()
    app = create_app(AppSettings(database_url="sqlite://"), engine=engine, task_queue=queue)
    factory = make_session_factory(engine)
    with TestClient(app) as client:
        yield client, factory, queue
    engine.dispose()


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def _seed_full_work(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        work = Work(
            title="红楼梦（测试节选）",
            author="曹雪芹",
            source_url="https://example.org/public-domain/hongloumeng",
            license_note="公版测试文本",
        )
        session.add(work)
        session.flush()
        characters = [
            Character(work_id=work.id, name="贾宝玉", alias_list=["宝玉"], mention_count=8),
            Character(work_id=work.id, name="林黛玉", alias_list=["黛玉"], mention_count=6),
        ]
        session.add_all(characters)
        session.flush()
        session.add(
            Relation(
                work_id=work.id,
                char_a=characters[0].id,
                char_b=characters[1].id,
                weight=4,
                normalized_weight=1.0,
            )
        )
        for number, title, content in [
            (3, "第三回 赏花", "春日赏花，笑语不断。"),
            (1, "第一回 初见", "宝玉与黛玉初次相见。"),
            (2, "第二回 论诗", "二人谈诗论画，其乐融融。"),
        ]:
            chapter = Chapter(work_id=work.id, chapter_no=number, title=title, content=content)
            session.add(chapter)
            session.flush()
            session.add(Sentiment(chapter_id=chapter.id, score=0.2, status="ok"))
        session.commit()
        return work.id


def test_post_work_returns_task_id_and_enqueues_crawl_task(api):
    client, factory, queue = api
    response = client.post(
        "/api/works",
        json={
            "title": "  红楼梦（新采集）  ",
            "source_url": " https://example.org/public-domain/hongloumeng-new ",
            "author": " 曹雪芹 ",
        },
    )

    assert response.status_code == 202
    body = response.json()
    UUID(body["task_id"])  # task_id 是合法的 UUID 字符串
    assert body["status"] == "queued"
    assert queue.pending_count == 1
    task = queue.get(body["task_id"])
    assert task is not None
    assert task.status == "queued"
    assert task.work_id == body["work_id"]
    assert task.title == "红楼梦（新采集）"
    assert task.source_url == "https://example.org/public-domain/hongloumeng-new"

    with factory() as session:
        work = session.get(Work, body["work_id"])
        assert work is not None
        assert work.title == "红楼梦（新采集）"
        assert work.author == "曹雪芹"
        assert work.source_url == task.source_url


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"source_url": "https://example.org/book/1"}, "title"),
        ({"title": "", "source_url": "https://example.org/book/1"}, "title"),
        ({"title": "   ", "source_url": "https://example.org/book/1"}, "title"),
        ({"title": "作品"}, "source_url"),
        ({"title": "作品", "source_url": "   "}, "source_url"),
        ({"title": "作品", "source_url": "not-a-url"}, "source_url"),
        ({"title": "作品", "source_url": "ftp://example.org/book/1"}, "source_url"),
        ({"title": "作品", "source_url": "https://"}, "source_url"),
        ({"title": "作品", "source_url": "https://example.org/a b"}, "source_url"),
        ({"title": "作品", "source_url": "https://example.org:bad/book"}, "source_url"),
        ({"title": "作" * 256, "source_url": "https://example.org/book/1"}, "title"),
        ({"title": "作品", "source_url": "https://example.org/" + "a" * 500}, "source_url"),
    ],
)
def test_post_work_rejects_invalid_arguments_with_400(api, payload, field):
    client, factory, queue = api
    response = client.post("/api/works", json=payload)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_ARGUMENT"
    assert field in detail["message"]
    with factory() as session:
        assert _count(session, Work) == 0
    assert queue.pending_count == 0


def test_malformed_json_is_a_structured_400(api):
    client, _, _ = api
    response = client.post(
        "/api/works",
        content='{"title": ',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_ARGUMENT"


def test_duplicate_source_url_returns_409_without_second_task(api):
    client, factory, queue = api
    payload = {"title": "作品甲", "source_url": "https://example.org/book/duplicate"}
    first = client.post("/api/works", json=payload)
    second = client.post("/api/works", json=payload)

    assert first.status_code == 202
    assert second.status_code == 409
    detail = second.json()["detail"]
    assert detail["code"] == "WORK_ALREADY_EXISTS"
    assert "source_url" in detail["message"]
    with factory() as session:
        assert _count(session, Work) == 1
    assert queue.pending_count == 1


def test_created_work_is_immediately_visible_in_list_and_detail(api):
    client, _, _ = api
    created = client.post(
        "/api/works",
        json={"title": "待采集作品", "source_url": "https://example.org/book/new"},
    ).json()

    works = client.get("/api/works")
    assert works.status_code == 200
    assert isinstance(works.json(), list)
    assert works.json() == [
        {
            "id": created["work_id"],
            "title": "待采集作品",
            "author": None,
            "chapter_count": 0,
            "character_count": 0,
            "relation_count": 0,
            "sentiment_ready": False,
        }
    ]
    detail = client.get(f"/api/works/{created['work_id']}")
    assert detail.status_code == 200
    assert detail.json()["source_url"] == "https://example.org/book/new"
    assert detail.json()["license_note"] is None


def test_work_list_keeps_array_shape_and_supports_limit_offset(api):
    client, factory, _ = api
    with factory() as session:
        session.add_all([Work(title=name) for name in ("作品甲", "作品乙", "作品丙")])
        session.commit()

    full = client.get("/api/works")
    assert [item["title"] for item in full.json()] == ["作品甲", "作品乙", "作品丙"]
    assert full.headers["X-Total-Count"] == "3"

    page = client.get("/api/works", params={"offset": 1, "limit": 1})
    assert page.status_code == 200
    assert [item["title"] for item in page.json()] == ["作品乙"]
    assert page.headers["X-Total-Count"] == "3"

    beyond = client.get("/api/works", params={"offset": 99})
    assert beyond.json() == []
    assert beyond.headers["X-Total-Count"] == "3"


def test_work_detail_returns_counts_and_sentiment_ready(api):
    client, factory, _ = api
    work_id = _seed_full_work(factory)
    response = client.get(f"/api/works/{work_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": work_id,
        "title": "红楼梦（测试节选）",
        "author": "曹雪芹",
        "chapter_count": 3,
        "character_count": 2,
        "relation_count": 1,
        "sentiment_ready": True,
        "source_url": "https://example.org/public-domain/hongloumeng",
        "license_note": "公版测试文本",
    }


def test_unknown_work_detail_returns_structured_404(api):
    client, _, _ = api
    response = client.get("/api/works/9999")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 201}, {"offset": -1}],
)
def test_invalid_pagination_is_a_structured_400(api, params):
    client, _, _ = api
    response = client.get("/api/works", params=params)
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_ARGUMENT"
    assert ("limit" in detail["message"]) or ("offset" in detail["message"])


def test_openapi_and_docs_expose_work_routes(api):
    client, _, _ = api
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {"get", "post"} <= set(paths["/api/works"])
    assert "get" in paths["/api/works/{work_id}"]


def test_task_queue_is_fifo_and_marks_dequeued_task_running():
    queue = CrawlTaskQueue()
    first = queue.enqueue(work_id=1, title="甲", source_url="https://example.org/a")
    second = queue.enqueue(work_id=2, title="乙", source_url="https://example.org/b")
    assert queue.pending_count == 2
    taken = queue.dequeue()
    assert taken is not None and taken.task_id == first.task_id
    assert taken.status == "running"
    assert queue.pending_count == 1
    first_after = queue.get(first.task_id)
    second_after = queue.get(second.task_id)
    assert first_after is not None and first_after.status == "running"
    assert second_after is not None and second_after.status == "queued"
    next_task = queue.dequeue()
    assert next_task is not None and next_task.task_id == second.task_id
    assert queue.dequeue() is None
    assert queue.get("missing") is None
