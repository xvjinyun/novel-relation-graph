"""问答接口测试：真实检索 + mock 模型，断言 200 / 400 / 503 与证据定位。"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.ai.client import LLMUnavailable
from app.ai.config import LLMSettings
from app.api.main import create_app
from app.api.settings import AppSettings
from app.db import make_session_factory
from app.models.entities import Chapter, Work


class FakeClient:
    def __init__(self, text: str = "宝玉与黛玉初见在第三回，宝玉称曾见过这个妹妹[E1]。"):
        self.settings = LLMSettings(
            api_base="https://llm.example.com/v1", api_key="fake", model="fake-model"
        )
        self.text = text
        self.calls = 0

    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        return self.text


class FailingClient(FakeClient):
    def chat(self, prompt: str, *, system=None, temperature=None, max_tokens=None) -> str:
        self.calls += 1
        raise LLMUnavailable("模型 503")


def make_client(llm_client) -> TestClient:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app(AppSettings(database_url="sqlite://"), engine=engine, llm_client=llm_client)
    factory = make_session_factory(engine)
    with factory() as session:
        work = Work(title="测试作品")
        session.add(work)
        session.flush()
        session.add(
            Chapter(
                work_id=work.id,
                chapter_no=3,
                title="第三回 林黛玉初进荣国府",
                content="黛玉入荣国府，宝玉初见黛玉，笑道：这个妹妹我曾见过的。",
            )
        )
        session.commit()
        work_id = work.id
    client = TestClient(app)
    client.work_id = work_id
    return client


def test_qa_returns_answer_with_evidence_and_citations():
    fake = FakeClient()
    client = make_client(fake)
    response = client.post(
        f"/api/works/{client.work_id}/qa", json={"question": "宝玉初见黛玉在第几回？"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["found"] is True
    assert body["citations"] == [1]
    assert body["evidence"][0]["chapter_no"] == 3
    assert "第三回" in body["evidence"][0]["chapter_title"]
    assert "妹妹我曾见过" in body["evidence"][0]["snippet"]
    assert body["source"] == "db"
    assert fake.calls == 1


def test_qa_without_evidence_returns_explicit_refusal_without_calling_model():
    fake = FakeClient()
    client = make_client(fake)
    response = client.post(
        f"/api/works/{client.work_id}/qa", json={"question": "量子纠缠与贝尔不等式"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["found"] is False
    assert body["evidence"] == []
    assert "未找到" in body["answer"]
    assert fake.calls == 0


def test_qa_second_identical_question_is_served_from_cache():
    fake = FakeClient()
    client = make_client(fake)
    payload = {"question": "宝玉初见黛玉在第几回？"}

    first = client.post(f"/api/works/{client.work_id}/qa", json=payload).json()
    second = client.post(f"/api/works/{client.work_id}/qa", json=payload).json()

    assert first["cached"] is False
    assert second["cached"] is True
    assert second["answer"] == first["answer"]
    assert fake.calls == 1, "缓存命中时不应再次调用模型"


def test_qa_rejects_empty_question():
    client = make_client(FakeClient())
    response = client.post(f"/api/works/{client.work_id}/qa", json={"question": "   "})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_ARGUMENT"


def test_qa_rejects_overlong_question():
    client = make_client(FakeClient())
    response = client.post(f"/api/works/{client.work_id}/qa", json={"question": "宝" * 301})
    assert response.status_code == 400


def test_qa_returns_503_when_model_unavailable():
    client = make_client(FailingClient())
    response = client.post(
        f"/api/works/{client.work_id}/qa", json={"question": "宝玉初见黛玉在第几回？"}
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "LLM_UNAVAILABLE"


def test_qa_unknown_work_returns_404():
    client = make_client(FakeClient())
    response = client.post("/api/works/9999/qa", json={"question": "宝玉"})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORK_NOT_FOUND"


def test_other_pages_still_work_when_qa_fails():
    client = make_client(FailingClient())
    assert client.get("/api/works").status_code == 200
    assert client.get(f"/api/works/{client.work_id}/graph").status_code == 200
    assert client.get(f"/api/works/{client.work_id}/sentiment").status_code == 200
