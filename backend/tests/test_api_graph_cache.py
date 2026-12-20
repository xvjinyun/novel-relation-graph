"""正式图谱/人物接口与按作品缓存的集成测试（#13）。"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.graph_cache import GraphCache, GraphSnapshot
from app.models.entities import Character, Relation, Work
from app.nlp.alias import AliasEntry
from app.nlp.cooccurrence import RelationEdge
from app.repository import replace_relations, save_aliases, save_character_counts

Api = tuple[TestClient, sessionmaker[Session], GraphCache]


@pytest.fixture()
def api() -> Api:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    cache = GraphCache(ttl_seconds=60, max_entries=8)
    app = create_app(AppSettings(database_url="sqlite://"), engine=engine, graph_cache=cache)
    factory = make_session_factory(engine)
    with TestClient(app) as client:
        yield client, factory, cache
    engine.dispose()


def _seed_five(factory: sessionmaker[Session]) -> dict:
    with factory() as session:
        work = Work(title="五人四边图谱测试", source_url="https://example.org/graph/five")
        session.add(work)
        session.flush()
        # 故意不按频次插入，验证接口按 mention_count 降序排序。
        specs = [
            ("王熙凤", ["凤姐"], 26),
            ("贾母", ["老祖宗"], 22),
            ("林黛玉", ["黛玉", "林妹妹"], 38),
            ("薛宝钗", ["宝钗"], 30),
            ("贾宝玉", ["宝玉"], 42),
        ]
        characters = {}
        for name, aliases, count in specs:
            row = Character(work_id=work.id, name=name, alias_list=aliases, mention_count=count)
            session.add(row)
            characters[name] = row
        session.flush()
        for name_a, name_b, weight, normalized in [
            ("贾宝玉", "林黛玉", 8, 1.0),
            ("贾宝玉", "薛宝钗", 5, 0.625),
            ("林黛玉", "薛宝钗", 3, 0.375),
            ("王熙凤", "贾母", 1, 0.125),
        ]:
            session.add(
                Relation(
                    work_id=work.id,
                    char_a=characters[name_a].id,
                    char_b=characters[name_b].id,
                    weight=weight,
                    normalized_weight=normalized,
                )
            )
        session.commit()
        return {
            "work_id": work.id,
            "ids": {name: row.id for name, row in characters.items()},
            "names": {row.id: name for name, row in characters.items()},
        }


def _edge_names(payload: dict, names: dict[int, str]) -> list[tuple[str, str, int]]:
    return [(names[e["source"]], names[e["target"]], e["weight"]) for e in payload["edges"]]


def test_graph_returns_five_nodes_four_weighted_edges_and_caches_hit(api):
    client, factory, cache = api
    seeded = _seed_five(factory)
    work_id = seeded["work_id"]

    first = client.get(f"/api/works/{work_id}/graph")
    assert first.status_code == 200
    payload = first.json()
    assert [n["name"] for n in payload["nodes"]] == [
        "贾宝玉",
        "林黛玉",
        "薛宝钗",
        "王熙凤",
        "贾母",
    ]
    assert [n["mention_count"] for n in payload["nodes"]] == [42, 38, 30, 26, 22]
    assert payload["truncated"] is False
    assert _edge_names(payload, seeded["names"]) == [
        ("贾宝玉", "林黛玉", 8),
        ("贾宝玉", "薛宝钗", 5),
        ("林黛玉", "薛宝钗", 3),
        ("王熙凤", "贾母", 1),
    ]
    assert cache.stats.hits == 0
    assert cache.stats.misses == 1

    second = client.get(f"/api/works/{work_id}/graph")
    assert second.status_code == 200
    assert second.json() == payload
    assert cache.stats.hits == 1
    assert cache.stats.misses == 1
    assert cache.stats.entries == 1


def test_cached_full_snapshot_serves_different_filters_without_reload(api):
    client, factory, cache = api
    seeded = _seed_five(factory)
    work_id = seeded["work_id"]
    assert client.get(f"/api/works/{work_id}/graph").status_code == 200

    sliced = client.get(f"/api/works/{work_id}/graph", params={"limit": 2, "min_weight": 5})
    assert sliced.status_code == 200
    body = sliced.json()
    assert [n["name"] for n in body["nodes"]] == ["贾宝玉", "林黛玉"]
    assert body["truncated"] is True
    assert _edge_names(body, seeded["names"]) == [("贾宝玉", "林黛玉", 8)]
    assert cache.stats.hits == 1
    assert cache.stats.misses == 1


def test_relation_replacement_invalidates_and_next_read_returns_new_weights(api):
    client, factory, cache = api
    seeded = _seed_five(factory)
    work_id = seeded["work_id"]
    assert client.get(f"/api/works/{work_id}/graph").status_code == 200

    with factory() as session:
        replace_relations(
            session,
            work_id,
            [
                RelationEdge("贾宝玉", "林黛玉", 11, 1.0),
                RelationEdge("薛宝钗", "王熙凤", 4, 4 / 11),
                RelationEdge("林黛玉", "贾母", 2, 2 / 11),
            ],
        )
        session.commit()
    assert cache.stats.invalidations == 1
    assert cache.stats.entries == 0

    reloaded = client.get(f"/api/works/{work_id}/graph").json()
    assert _edge_names(reloaded, seeded["names"]) == [
        ("贾宝玉", "林黛玉", 11),
        ("薛宝钗", "王熙凤", 4),
        ("林黛玉", "贾母", 2),
    ]
    assert (cache.stats.hits, cache.stats.misses) == (0, 2)

    # 分析清空关系也必须失效，避免继续返回旧边。
    with factory() as session:
        replace_relations(session, work_id, [])
        session.commit()
    assert client.get(f"/api/works/{work_id}/graph").json()["edges"] == []
    assert (cache.stats.hits, cache.stats.misses, cache.stats.invalidations) == (0, 3, 2)


def test_character_count_and_alias_updates_also_invalidate_graph(api):
    client, factory, cache = api
    seeded = _seed_five(factory)
    work_id = seeded["work_id"]
    assert client.get(f"/api/works/{work_id}/graph").status_code == 200

    with factory() as session:
        save_character_counts(session, work_id, {"贾母": 99, "贾宝玉": 1})
        session.commit()
    nodes = client.get(f"/api/works/{work_id}/graph").json()["nodes"]
    assert nodes[0]["name"] == "贾母" and nodes[0]["mention_count"] == 99

    with factory() as session:
        save_aliases(
            session,
            work_id,
            [AliasEntry(main_name="贾宝玉", alias="怡红公子", source="manual", confirmed=True)],
        )
        session.commit()
    nodes = client.get(f"/api/works/{work_id}/graph").json()["nodes"]
    by_name = {node["name"]: node for node in nodes}
    assert by_name["贾宝玉"]["alias_list"] == ["怡红公子"]
    assert cache.stats.misses == 3
    assert cache.stats.invalidations == 2


def test_character_list_is_sorted_and_missing_character_is_404(api):
    client, factory, _ = api
    seeded = _seed_five(factory)
    work_id = seeded["work_id"]

    response = client.get(f"/api/works/{work_id}/characters")
    assert response.status_code == 200
    rows = response.json()
    assert [row["name"] for row in rows] == ["贾宝玉", "林黛玉", "薛宝钗", "王熙凤", "贾母"]
    assert [row["mention_count"] for row in rows] == [42, 38, 30, 26, 22]
    assert rows[1]["alias_list"] == ["黛玉", "林妹妹"]
    assert rows[0]["id"] == seeded["ids"]["贾宝玉"]

    missing = client.get(f"/api/works/{work_id}/characters/999999")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "CHARACTER_NOT_FOUND"
    unknown = client.get("/api/works/999999/characters")
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "WORK_NOT_FOUND"


def test_unknown_work_graph_is_404_and_not_cached(api):
    client, _, cache = api
    response = client.get("/api/works/999999/graph")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"
    assert cache.stats.misses == 0 and cache.stats.entries == 0


def test_ttl_lru_and_explicit_invalidation_bound_cache_lifetime():
    now = [0.0]
    cache = GraphCache(ttl_seconds=60, max_entries=2, clock=lambda: now[0])
    snapshot = GraphSnapshot()
    cache.set(1, snapshot)
    assert cache.get(1) is snapshot
    now[0] = 61.0
    assert cache.get(1) is None
    assert cache.stats.hits == 1 and cache.stats.misses == 1

    now[0] = 100.0
    cache.set(1, snapshot)
    cache.set(2, snapshot)
    assert cache.get(1) is snapshot  # work 1 becomes most recently used
    cache.set(3, snapshot)  # evicts least-recently-used work 2
    assert cache.get(2) is None
    assert cache.get(1) is snapshot and cache.get(3) is snapshot
    assert cache.stats.entries == 2
    assert cache.invalidate(999) is False
    assert cache.invalidate(1) is True
    assert cache.stats.invalidations == 1


def test_graph_performance_100_nodes_and_cache_hit_latency(api):
    client, factory, cache = api
    with factory() as session:
        work = Work(title="百节点性能测试")
        session.add(work)
        session.flush()
        characters = [
            Character(
                work_id=work.id,
                name=f"人物{index:03d}",
                alias_list=[f"别名{index:03d}"],
                mention_count=200 - index,
            )
            for index in range(100)
        ]
        session.add_all(characters)
        session.flush()
        relations = []
        for index in range(100):
            for step in range(1, 5):
                relations.append(
                    Relation(
                        work_id=work.id,
                        char_a=characters[index].id,
                        char_b=characters[(index + step) % 100].id,
                        weight=100 - step,
                        normalized_weight=(100 - step) / 100,
                    )
                )
        session.add_all(relations)
        session.commit()
        work_id = work.id

    started = time.perf_counter()
    first = client.get(f"/api/works/{work_id}/graph", params={"limit": 100})
    first_elapsed = time.perf_counter() - started
    assert first.status_code == 200
    assert len(first.json()["nodes"]) == 100
    assert len(first.json()["edges"]) == 400
    assert first_elapsed < 3.0

    started = time.perf_counter()
    second = client.get(f"/api/works/{work_id}/graph", params={"limit": 100})
    second_elapsed = time.perf_counter() - started
    assert second.status_code == 200
    assert second.json() == first.json()
    assert second_elapsed < first_elapsed
    assert (cache.stats.hits, cache.stats.misses) == (1, 1)
