"""只读契约桩接口测试（#16 / #17 / #20 的数据契约）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.models.entities import Chapter, Character, Relation, Sentiment, Work


def _seed(session: Session) -> dict[str, int]:
    work = Work(title="测试作品", author="佚名")
    other = Work(title="另一部作品", author="佚名")
    session.add_all([work, other])
    session.flush()

    entries = [
        ("林黛玉", ["黛玉", "林妹妹"], 30),
        ("贾宝玉", ["宝玉"], 40),
        ("薛宝钗", ["宝钗"], 20),
        ("王熙凤", ["凤姐"], 10),
    ]
    characters: dict[str, Character] = {}
    for name, aliases, count in entries:
        row = Character(work_id=work.id, name=name, alias_list=aliases, mention_count=count)
        session.add(row)
        characters[name] = row
    session.flush()

    pairs = [("林黛玉", "贾宝玉", 8), ("林黛玉", "薛宝钗", 5), ("贾宝玉", "王熙凤", 2)]
    for name_a, name_b, weight in pairs:
        session.add(
            Relation(
                work_id=work.id,
                char_a=characters[name_a].id,
                char_b=characters[name_b].id,
                weight=weight,
                normalized_weight=weight / 8,
            )
        )

    contents = [
        (1, "第一回", "林黛玉初见贾宝玉，宝玉笑道：这个妹妹我曾见过的。", 0.4),
        (2, "第二回", "宝钗劝宝玉读书，宝玉不悦，黛玉在旁冷笑。", -0.3),
        (3, "第三回", "凤姐理事，众人皆服。", None),
    ]
    for no, title, text, score in contents:
        chapter = Chapter(work_id=work.id, chapter_no=no, title=title, content=text)
        session.add(chapter)
        session.flush()
        if score is not None:
            session.add(Sentiment(chapter_id=chapter.id, score=score, status="ok"))

    session.add(Chapter(work_id=other.id, chapter_no=1, title="另一回", content="无关正文"))
    session.commit()
    return {"work_id": work.id, "other_work_id": other.id, **{
        name: row.id for name, row in characters.items()
    }}


@pytest.fixture()
def api():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app(AppSettings(database_url="sqlite://", graph_node_limit=3), engine=engine)
    factory = make_session_factory(engine)
    with factory() as session:
        ids = _seed(session)
    with TestClient(app) as client:
        yield client, ids


def test_health(api):
    client, _ = api
    assert client.get("/api/health").json() == {"status": "ok"}


def test_list_works_returns_counts(api):
    client, ids = api
    payload = client.get("/api/works").json()
    assert len(payload) == 2
    first = next(item for item in payload if item["id"] == ids["work_id"])
    assert first["chapter_count"] == 3
    assert first["character_count"] == 4
    assert first["relation_count"] == 3
    assert first["sentiment_ready"] is False  # 第 3 章尚无情感值


def test_graph_default_limit_truncates(api):
    client, ids = api
    payload = client.get(f"/api/works/{ids['work_id']}/graph").json()
    assert payload["truncated"] is True
    assert len(payload["nodes"]) == 3
    kept = {node["id"] for node in payload["nodes"]}
    assert all(edge["source"] in kept and edge["target"] in kept for edge in payload["edges"])


def test_graph_filters_by_min_weight(api):
    client, ids = api
    payload = client.get(f"/api/works/{ids['work_id']}/graph", params={"limit": 10}).json()
    assert len(payload["nodes"]) == 4
    assert len(payload["edges"]) == 3

    filtered = client.get(
        f"/api/works/{ids['work_id']}/graph", params={"limit": 10, "min_weight": 5}
    ).json()
    assert len(filtered["edges"]) == 2
    assert all(edge["weight"] >= 5 for edge in filtered["edges"])


def test_graph_unknown_work_returns_404(api):
    client, _ = api
    response = client.get("/api/works/9999/graph")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"


def test_character_detail_lists_relations_by_weight(api):
    client, ids = api
    payload = client.get(
        f"/api/works/{ids['work_id']}/characters/{ids['林黛玉']}"
    ).json()
    assert payload["name"] == "林黛玉"
    assert payload["mention_count"] == 30
    weights = [item["weight"] for item in payload["relations"]]
    assert weights == sorted(weights, reverse=True)
    assert [item["name"] for item in payload["relations"]][0] == "贾宝玉"


def test_character_appearance_counts_and_total_chapters(api):
    client, ids = api
    payload = client.get(
        f"/api/works/{ids['work_id']}/characters/{ids['林黛玉']}"
    ).json()
    assert payload["total_chapters"] == 3
    appearance = {item["chapter_no"]: item["count"] for item in payload["appearance"]}
    assert appearance[1] == 1  # 「林黛玉」按最长优先计 1 次，不被「黛玉」重复计数
    assert appearance[2] == 1  # 第 2 章以别名「黛玉」出现


def test_character_of_other_work_returns_404(api):
    client, ids = api
    response = client.get(f"/api/works/{ids['other_work_id']}/characters/{ids['林黛玉']}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CHARACTER_NOT_FOUND"


def test_chapter_detail_returns_content_and_sentiment(api):
    client, ids = api
    payload = client.get(f"/api/works/{ids['work_id']}/chapters/2").json()
    assert payload["chapter_no"] == 2
    assert "宝钗劝宝玉读书" in payload["content"]
    assert payload["sentiment"]["score"] == pytest.approx(-0.3)
    # 末章判断依赖总章节数，缺了这个字段前端就只能盲跳
    assert payload["total_chapters"] == 3

    missing = client.get(f"/api/works/{ids['work_id']}/chapters/99")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "CHAPTER_NOT_FOUND"


def test_sentiment_curve_marks_pending(api):
    client, ids = api
    payload = client.get(f"/api/works/{ids['work_id']}/sentiment").json()
    assert payload["total_chapters"] == 3
    assert payload["pending"] is True
    assert [point["chapter_no"] for point in payload["points"]] == [1, 2, 3]
    assert payload["points"][2]["status"] == "pending"
    assert payload["points"][0]["score"] == pytest.approx(0.4)
