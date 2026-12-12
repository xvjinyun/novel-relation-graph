"""RAG 编排测试：真实检索 + mock 模型（不产生任何 API 调用）。"""

from __future__ import annotations

import pytest

from app.ai.config import LLMSettings
from app.ai.rag import InvalidQuestion, RagService
from app.api.retrieval import DbKeywordRetriever, SearchService
from app.models.entities import Chapter, Work


class FakeClient:
    def __init__(self, text: str):
        self.settings = LLMSettings(
            api_base="https://llm.example.com/v1", api_key="fake", model="fake-model"
        )
        self.text = text
        self.calls = 0
        self.prompts: list[str] = []

    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        return self.text


@pytest.fixture()
def work_id(session) -> int:
    work = Work(title="测试作品")
    session.add(work)
    session.flush()
    session.add_all(
        [
            Chapter(
                work_id=work.id,
                chapter_no=3,
                title="第三回 林黛玉初进荣国府",
                content="黛玉入荣国府，宝玉初见黛玉，笑道：这个妹妹我曾见过的。",
            ),
            Chapter(
                work_id=work.id,
                chapter_no=4,
                title="第四回",
                content="宝玉梦游太虚幻境，见金陵十二钗册页，醒后神思恍惚。",
            ),
        ]
    )
    session.commit()
    return work.id


def make_service(text: str) -> tuple[RagService, FakeClient]:
    client = FakeClient(text)
    return RagService(client, SearchService(DbKeywordRetriever())), client


def test_answer_cites_evidence(session, work_id):
    service, client = make_service("宝玉与黛玉初见在第三回，宝玉称曾见过这个妹妹[E1]。")
    result = service.answer(session, work_id, "宝玉和黛玉第一次见面在哪里？")

    assert result.found is True
    assert result.citations == [1]
    assert result.evidence[0].chapter_no == 3
    assert client.calls == 1
    assert "[E1]" in client.prompts[0]


def test_no_evidence_skips_model_call(session, work_id):
    service, client = make_service("不该被调用")
    result = service.answer(session, work_id, "量子纠缠与贝尔不等式")

    assert result.found is False
    assert result.evidence == []
    assert result.answer.startswith("原文中未找到与问题相关的证据")
    assert client.calls == 0


def test_model_says_insufficient_is_normalized(session, work_id):
    service, _ = make_service("原文中未找到足够依据，无法回答该问题。")
    result = service.answer(session, work_id, "宝玉黛玉初见")

    assert result.found is False
    assert result.answer.startswith("原文中未找到与问题相关的证据")


def test_not_found_wording_inside_a_real_answer_keeps_citations(session, work_id):
    """「未找到」只是句中的普通词，不能整段作废——判据是可解析的证据编号。"""

    text = "书中未找到黛玉母亲的详细描写，但可知其早年为黛玉延师[E1]。"
    service, _ = make_service(text)
    result = service.answer(session, work_id, "宝玉初见黛玉")

    assert result.found is True
    assert result.citations == [1]
    assert result.answer == text


def test_answer_without_any_citation_is_treated_as_unsupported(session, work_id):
    service, _ = make_service("宝玉与黛玉初见在第三回。")  # 结论对，但没有标 [E1]
    result = service.answer(session, work_id, "宝玉初见黛玉")

    assert result.found is False
    assert result.citations == []
    assert result.answer.startswith("原文中未找到与问题相关的证据")


def test_repeat_question_hits_cache_without_second_model_call(session, work_id):
    service, client = make_service("宝玉与黛玉初见在第三回[E1]。")

    first = service.answer(session, work_id, "宝玉初见黛玉")
    second = service.answer(session, work_id, "宝玉初见黛玉")

    assert first.cached is False
    assert second.cached is True
    assert client.calls == 1
    assert second.answer == first.answer
    assert second.citations == [1]


def test_empty_question_rejected(session, work_id):
    service, client = make_service("x")
    with pytest.raises(InvalidQuestion):
        service.answer(session, work_id, "   ")
    assert client.calls == 0


def test_overlong_question_rejected(session, work_id):
    service, client = make_service("x")
    with pytest.raises(InvalidQuestion) as excinfo:
        service.answer(session, work_id, "宝" * 301)
    assert "300" in str(excinfo.value)
    assert client.calls == 0


def test_out_of_range_citations_are_dropped(session, work_id):
    service, _ = make_service("据原文记载宝玉初见黛玉[E1]，另见[E9]。")
    result = service.answer(session, work_id, "宝玉初见黛玉")
    assert result.citations == [1]


def test_degraded_flag_propagates_from_search(session, work_id):
    class DegradedRetriever(DbKeywordRetriever):
        def search(self, session, work_id, query, top_k):
            result = super().search(session, work_id, query, top_k)
            from app.api.retrieval import SearchResult

            return SearchResult(evidence=result.evidence, source="db", degraded=True)

    client = FakeClient("宝玉初见黛玉于第三回[E1]。")
    service = RagService(client, SearchService(DegradedRetriever()))
    result = service.answer(session, work_id, "宝玉初见黛玉")
    assert result.degraded is True
