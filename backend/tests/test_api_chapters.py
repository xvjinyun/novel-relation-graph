"""章节列表与章节正文 REST 接口集成测试（#12）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.models.entities import Chapter, Sentiment, Work

Api = tuple[TestClient, sessionmaker[Session]]


@pytest.fixture()
def api() -> Api:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app(AppSettings(database_url="sqlite://"), engine=engine)
    factory = make_session_factory(engine)
    with TestClient(app) as client:
        yield client, factory
    engine.dispose()


def _seed_work(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        work = Work(title="章节接口测试作品", author="测试作者")
        session.add(work)
        session.flush()
        for number, title, content, score in [
            (3, "第三回 赏花", "春日赏花，笑语不断。", -0.2),
            (1, "第一回 初见", "宝玉与黛玉初次相见。", 0.4),
            (2, "第二回 论诗", "二人谈诗论画，其乐融融。", None),
        ]:
            chapter = Chapter(work_id=work.id, chapter_no=number, title=title, content=content)
            session.add(chapter)
            session.flush()
            if score is not None:
                session.add(Sentiment(chapter_id=chapter.id, score=score, status="ok"))
        session.commit()
        return work.id


def test_chapter_list_is_sorted_and_paginated(api):
    client, factory = api
    work_id = _seed_work(factory)

    full = client.get(f"/api/works/{work_id}/chapters")
    assert full.status_code == 200
    body = full.json()
    assert body["total"] == 3
    assert (body["limit"], body["offset"]) == (50, 0)
    assert [item["chapter_no"] for item in body["items"]] == [1, 2, 3]
    assert all(item["id"] > 0 and item["content_length"] > 0 for item in body["items"])

    page = client.get(f"/api/works/{work_id}/chapters", params={"offset": 1, "limit": 2}).json()
    assert page["total"] == 3
    assert (page["limit"], page["offset"]) == (2, 1)
    assert [item["chapter_no"] for item in page["items"]] == [2, 3]
    assert [item["title"] for item in page["items"]] == ["第二回 论诗", "第三回 赏花"]


def test_unknown_work_chapters_returns_structured_404(api):
    client, _ = api
    response = client.get("/api/works/9999/chapters")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_invalid_chapter_pagination_is_a_structured_400(api, params):
    client, factory = api
    work_id = _seed_work(factory)
    response = client.get(f"/api/works/{work_id}/chapters", params=params)
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_ARGUMENT"
    assert ("limit" in detail["message"]) or ("offset" in detail["message"])


def test_formal_chapter_detail_preserves_contract_fields(api):
    client, factory = api
    work_id = _seed_work(factory)
    response = client.get(f"/api/works/{work_id}/chapters/2")

    assert response.status_code == 200
    assert response.json() == {
        "work_id": work_id,
        "chapter_no": 2,
        "title": "第二回 论诗",
        "content": "二人谈诗论画，其乐融融。",
        "sentiment": None,
        "total_chapters": 3,
    }
    missing = client.get(f"/api/works/{work_id}/chapters/99")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "CHAPTER_NOT_FOUND"


def test_openapi_exposes_chapter_routes(api):
    client, _ = api
    paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/api/works/{work_id}/chapters"]
    assert "get" in paths["/api/works/{work_id}/chapters/{chapter_no}"]
