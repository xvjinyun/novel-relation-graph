"""检索环节测试：数据库关键词降级实现与 ES 回退。"""

from __future__ import annotations

import httpx

from app.api.retrieval import (
    DbKeywordRetriever,
    ElasticsearchRetriever,
    SearchService,
    build_snippet,
    query_terms,
)
from app.models.entities import Chapter, Work


def seed(session) -> int:
    work = Work(title="测试作品")
    session.add(work)
    session.flush()
    rows = [
        (1, "第一回", "姑苏城中甄士隐，与寄居葫芦庙的贾雨村相识，赠银助其赴京。"),
        (2, "第二回", "贾雨村革职后游历扬州，入林如海府中教读林黛玉。"),
        (3, "第三回", "黛玉入荣国府，宝玉初见黛玉，笑道这个妹妹我曾见过。"),
        (4, "第四回", "宝玉梦游太虚幻境，见金陵十二钗册页。"),
    ]
    for no, title, text in rows:
        session.add(Chapter(work_id=work.id, chapter_no=no, title=title, content=text))
    session.commit()
    return work.id


def test_query_terms_splits_into_bigrams_and_drops_punctuation():
    terms = query_terms("宝玉，黛玉是谁？")
    assert "宝玉" in terms
    assert "黛玉" in terms
    assert all(len(term) == 2 for term in terms)


def test_db_retriever_returns_most_relevant_chapters(session):
    work_id = seed(session)
    result = DbKeywordRetriever().search(session, work_id, "宝玉初见黛玉", 4)

    assert result.source == "db"
    assert result.degraded is False
    assert result.evidence
    top = result.evidence[0]
    assert top.chapter_no == 3
    assert "妹妹我曾见过" in top.snippet
    assert top.label.startswith("第 3 章")


def test_db_retriever_returns_empty_when_no_term_matches(session):
    work_id = seed(session)
    result = DbKeywordRetriever().search(session, work_id, "量子力学与薛定谔方程", 4)
    assert result.evidence == []


def test_top_k_limits_evidence_count(session):
    work_id = seed(session)
    for no in range(5, 9):
        session.add(
            Chapter(work_id=work_id, chapter_no=no, title=f"第{no}回", content="宝玉与黛玉对谈。")
        )
    session.commit()

    result = DbKeywordRetriever().search(session, work_id, "宝玉黛玉", 2)
    assert len(result.evidence) == 2


def test_snippet_marks_truncation():
    text = "前" * 100 + "宝玉" + "后" * 100
    snippet = build_snippet(text, ["宝玉"], radius=10)
    assert snippet.startswith("……")
    assert snippet.endswith("……")
    assert "宝玉" in snippet


def test_es_retriever_parses_hits():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/_search")
        return httpx.Response(
            200,
            json={
                "hits": {
                    "hits": [
                        {
                            "_score": 7.5,
                            "_source": {
                                "chapter_no": 3,
                                "title": "第三回",
                                "content": "黛玉入荣国府",
                            },
                            "highlight": {"content": ["<em>黛玉</em>入荣国府"]},
                        }
                    ]
                }
            },
        )

    retriever = ElasticsearchRetriever(
        "http://es:9200", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    result = retriever.search(None, 1, "黛玉", 4)  # type: ignore[arg-type]
    assert result.source == "es"
    assert result.evidence[0].chapter_no == 3
    assert "黛玉" in result.evidence[0].snippet


def test_es_hits_without_chapter_no_are_skipped():
    """缺章节号的命中不能让前端显示「第 0 章」并跳到 404，直接丢弃。"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "hits": {
                    "hits": [
                        {"_score": 9.0, "_source": {"title": "无编号片段", "content": "黛玉"}},
                        {
                            "_score": 8.0,
                            "_source": {"chapter_no": "3", "title": "第三回", "content": "黛玉入府"},
                            "highlight": {"content": ["<em>黛玉</em>入府"]},
                        },
                    ]
                }
            },
        )

    retriever = ElasticsearchRetriever(
        "http://es:9200", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    result = retriever.search(None, 1, "黛玉", 4)  # type: ignore[arg-type]

    assert len(result.evidence) == 1
    assert result.evidence[0].chapter_no == 3


def test_es_failure_falls_back_to_db_and_marks_degraded(session):
    work_id = seed(session)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("es down", request=request)

    retriever = ElasticsearchRetriever(
        "http://es:9200", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    result = retriever.search(session, work_id, "宝玉黛玉", 4)

    assert result.degraded is True
    assert result.source == "db"
    assert result.evidence


def test_search_service_delegates_to_configured_retriever(session):
    work_id = seed(session)
    service = SearchService(DbKeywordRetriever())
    result = service.search(session, work_id, "太虚幻境", top_k=2)
    assert result.evidence[0].chapter_no == 4
    assert result.evidence[0].score >= 2
