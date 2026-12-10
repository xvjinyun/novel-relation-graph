"""AI 业务编排测试：全部使用假客户端，不产生真实调用。"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.ai.cache import AiCache
from app.ai.client import LLMUnavailable
from app.ai.config import LLMSettings
from app.ai.service import AiService, AiTargetNotFound
from app.models.entities import Chapter, Character, Relation, Work

SUMMARY_TEXT = "本章写宝玉与黛玉初次相见，二人一见如故，为后文情缘埋下伏笔。"
BIO_TEXT = "林黛玉，出身书香门第，与贾宝玉情意相投，全书出场集中于前三回，戏份密集。"


class FakeClient:
    """记录调用次数与提示词，便于断言提示词内容与缓存命中。"""

    def __init__(self, texts: list[str] | None = None):
        self.settings = LLMSettings(
            api_base="https://llm.example.com/v1", api_key="fake", model="fake-model"
        )
        self.texts = texts or [SUMMARY_TEXT, BIO_TEXT]
        self.prompts: list[str] = []
        self.calls = 0

    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        index = min(self.calls - 1, len(self.texts) - 1)
        return self.texts[index]


class FailingClient(FakeClient):
    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        raise LLMUnavailable("模型不可用")


def seed(session) -> dict[str, int]:
    work = Work(title="测试作品", author="佚名")
    session.add(work)
    session.flush()

    for no, text in [(1, "宝玉见黛玉，笑道：这个妹妹我曾见过。"), (2, "黛玉独坐，想起母亲，垂泪不止。")]:
        session.add(Chapter(work_id=work.id, chapter_no=no, title=f"第{no}回", content=text))

    baoyu = Character(work_id=work.id, name="贾宝玉", alias_list=["宝玉"], mention_count=6)
    daiyu = Character(work_id=work.id, name="林黛玉", alias_list=["黛玉"], mention_count=5)
    session.add_all([baoyu, daiyu])
    session.flush()
    session.add(
        Relation(work_id=work.id, char_a=baoyu.id, char_b=daiyu.id, weight=4, normalized_weight=1)
    )
    session.commit()
    return {"work_id": work.id, "baoyu": baoyu.id, "daiyu": daiyu.id}


def test_summary_is_cached_after_first_call(session):
    ids = seed(session)
    client = FakeClient()
    service = AiService(client)

    first = service.summarize_chapter(session, ids["work_id"], 1)
    second = service.summarize_chapter(session, ids["work_id"], 1)

    assert first.cached is False
    assert second.cached is True
    assert second.text == first.text
    assert client.calls == 1
    assert session.scalar(select(AiCache).where(AiCache.key.like("summary:%"))) is not None


def test_summary_refresh_bypasses_cache(session):
    ids = seed(session)
    client = FakeClient(["这是第一次生成的章节摘要内容，长度足够用于校验。", "这是第二次生成的章节摘要内容，长度同样足够校验。"])
    service = AiService(client)

    service.summarize_chapter(session, ids["work_id"], 1)
    refreshed = service.summarize_chapter(session, ids["work_id"], 1, refresh=True)

    assert refreshed.cached is False
    assert client.calls == 2
    assert "第二次" in refreshed.text


def test_summary_prompt_contains_chapter_text_and_guardrails(session):
    ids = seed(session)
    client = FakeClient()
    service = AiService(client)

    service.summarize_chapter(session, ids["work_id"], 1)

    prompt = client.prompts[0]
    assert "第 1 章" in prompt
    assert "这个妹妹我曾见过" in prompt
    assert "不得编造" in prompt


def test_missing_chapter_raises_not_found(session):
    ids = seed(session)
    service = AiService(FakeClient())
    with pytest.raises(AiTargetNotFound) as excinfo:
        service.summarize_chapter(session, ids["work_id"], 99)
    assert excinfo.value.code == "CHAPTER_NOT_FOUND"


def test_bio_uses_relations_and_appearance_in_prompt(session):
    ids = seed(session)
    client = FakeClient([BIO_TEXT])
    service = AiService(client)

    result = service.character_bio(session, ids["work_id"], ids["daiyu"])

    assert result.text == BIO_TEXT
    prompt = client.prompts[0]
    assert "林黛玉" in prompt
    assert "贾宝玉（共现 4 次）" in prompt
    assert "全书共 2 章" in prompt


def test_bio_cached_and_not_found_for_other_work(session):
    ids = seed(session)
    client = FakeClient([BIO_TEXT])
    service = AiService(client)

    service.character_bio(session, ids["work_id"], ids["daiyu"])
    again = service.character_bio(session, ids["work_id"], ids["daiyu"])
    assert again.cached is True
    assert client.calls == 1

    with pytest.raises(AiTargetNotFound):
        service.character_bio(session, ids["work_id"], 9999)


def test_model_failure_does_not_write_cache(session):
    ids = seed(session)
    service = AiService(FailingClient())

    with pytest.raises(LLMUnavailable):
        service.summarize_chapter(session, ids["work_id"], 1)

    assert list(session.scalars(select(AiCache))) == []


def test_too_short_reply_is_rejected(session):
    ids = seed(session)
    service = AiService(FakeClient(["太短"]))

    with pytest.raises(LLMUnavailable):
        service.summarize_chapter(session, ids["work_id"], 1)
