"""AI 接口测试：摘要 / 人物小传的 HTTP 行为（404、503、缓存标志）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.ai.client import LLMNotConfigured
from app.ai.config import LLMSettings
from app.ai.service import AiService
from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.models.entities import Chapter, Character, Work

SUMMARY_TEXT = "本章写宝玉与黛玉初次相见，二人一见如故，为后文的情缘埋下伏笔。"


class FakeClient:
    def __init__(self, text: str = SUMMARY_TEXT):
        self.settings = LLMSettings(
            api_base="https://llm.example.com/v1", api_key="fake", model="fake-model"
        )
        self.text = text
        self.calls = 0

    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        return self.text


class UnconfiguredClient(FakeClient):
    """模拟真实客户端在缺少环境变量时的行为：直接抛 LLMNotConfigured。"""

    def __init__(self):
        super().__init__()
        self.settings = LLMSettings()

    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        raise LLMNotConfigured(self.settings.missing_fields())


def _seed(session: Session) -> dict[str, int]:
    work = Work(title="测试作品")
    session.add(work)
    session.flush()
    session.add(Chapter(work_id=work.id, chapter_no=1, title="第一回", content="宝玉与黛玉初见。"))
    character = Character(work_id=work.id, name="贾宝玉", alias_list=["宝玉"], mention_count=5)
    session.add(character)
    session.commit()
    return {"work_id": work.id, "character_id": character.id}


def _make_client(llm_client) -> TestClient:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app(AppSettings(database_url="sqlite://"), engine=engine, llm_client=llm_client)
    factory = make_session_factory(engine)
    with factory() as session:
        ids = _seed(session)
    client = TestClient(app)
    client.ids = ids
    return client


def test_summary_endpoint_returns_text_and_cache_flag():
    fake = FakeClient()
    client = _make_client(fake)
    url = f"/api/works/{client.ids['work_id']}/chapters/1/summary"

    first = client.post(url)
    assert first.status_code == 200
    body = first.json()
    assert body["summary"] == SUMMARY_TEXT
    assert body["cached"] is False
    assert body["prompt_version"]
    assert fake.calls == 1

    second = client.post(url)
    assert second.json()["cached"] is True
    assert fake.calls == 1


def test_summary_endpoint_404_for_unknown_chapter():
    client = _make_client(FakeClient())
    response = client.post(f"/api/works/{client.ids['work_id']}/chapters/99/summary")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CHAPTER_NOT_FOUND"


def test_summary_endpoint_503_when_llm_not_configured():
    client = _make_client(UnconfiguredClient())
    response = client.post(f"/api/works/{client.ids['work_id']}/chapters/1/summary")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "LLM_NOT_CONFIGURED"
    assert "LLM_API_KEY" in detail["message"]


def test_bio_endpoint_returns_name_and_bio():
    client = _make_client(FakeClient())
    url = f"/api/works/{client.ids['work_id']}/characters/{client.ids['character_id']}/bio"

    response = client.get(url)
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "贾宝玉"
    assert body["bio"] == SUMMARY_TEXT

    refreshed = client.get(url, params={"refresh": True})
    assert refreshed.json()["cached"] is False


def test_ai_service_injected_into_app_state():
    app = create_app(AppSettings(database_url="sqlite://"), engine=create_engine("sqlite://"))
    assert isinstance(app.state.ai_service, AiService)


@pytest.mark.parametrize("path", ["/api/works/1/chapters/1/summary"])
def test_ai_endpoints_do_not_break_readonly_routes(path):
    client = _make_client(FakeClient())
    assert client.get("/api/works").status_code == 200
    assert client.get(f"/api/works/{client.ids['work_id']}/graph").status_code == 200
