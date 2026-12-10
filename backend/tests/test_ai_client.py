"""大模型客户端测试：全部走 httpx MockTransport，不产生任何真实网络请求与费用。"""

from __future__ import annotations

import httpx
import pytest

from app.ai.client import LLMClient, LLMNotConfigured, LLMUnavailable
from app.ai.config import LLMSettings


def make_settings(**overrides) -> LLMSettings:
    defaults = {
        "api_base": "https://llm.example.com/v1",
        "api_key": "test-key",
        "model": "demo-model",
        "timeout_seconds": 5.0,
        "max_attempts": 3,
        "backoff_seconds": 0.5,
        "max_requests_per_minute": 30,
    }
    defaults.update(overrides)
    return LLMSettings(**defaults)


def ok_body(text: str = "这是模型返回的摘要文本。") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def make_client(handler, settings=None, sleeps=None):
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return LLMClient(
        settings or make_settings(),
        http_client=http,
        sleep=lambda seconds: sleeps.append(seconds) if sleeps is not None else None,
    )


def test_missing_config_lists_env_names():
    settings = LLMSettings(api_base="", api_key="", model="")
    client = LLMClient(settings)
    assert settings.configured is False
    with pytest.raises(LLMNotConfigured) as excinfo:
        client.chat("你好")
    assert "LLM_API_KEY" in str(excinfo.value)
    assert excinfo.value.missing == ["LLM_API_BASE", "LLM_API_KEY", "LLM_MODEL"]


def test_successful_call_returns_content_and_sends_auth_header():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return ok_body("摘要：宝玉与黛玉初见。")

    text = make_client(handler).chat("写出摘要", system="你是编辑")
    assert text == "摘要：宝玉与黛玉初见。"
    assert seen["url"].endswith("/chat/completions")
    assert seen["auth"] == "Bearer test-key"


def test_retries_on_server_error_then_succeeds():
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(500, json={"error": "boom"})
        return ok_body()

    client = make_client(handler, sleeps=sleeps)
    assert client.chat("你好")
    assert calls["count"] == 3
    assert sleeps == [0.5, 1.0]


def test_gives_up_after_max_attempts_with_friendly_error():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(503, json={"error": "unavailable"})

    client = make_client(handler, sleeps=[])
    with pytest.raises(LLMUnavailable) as excinfo:
        client.chat("你好")
    assert calls["count"] == 3
    assert "3 次" in str(excinfo.value)


def test_client_error_is_not_retried():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"error": "invalid api key"})

    client = make_client(handler, sleeps=[])
    with pytest.raises(LLMUnavailable):
        client.chat("你好")
    assert calls["count"] == 1


def test_empty_content_is_treated_as_retryable():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(200, json={"choices": []})
        return ok_body("第二次拿到了内容。")

    client = make_client(handler, sleeps=[])
    assert client.chat("你好") == "第二次拿到了内容。"
    assert calls["count"] == 2


def test_rate_limit_waits_before_exceeding_per_minute():
    clock_values = [0.0, 1.0, 2.0]
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return ok_body()

    client = make_client(
        handler,
        settings=make_settings(max_requests_per_minute=2),
        sleeps=sleeps,
    )
    client._clock = lambda: clock_values.pop(0) if clock_values else 100.0

    client.chat("第一问")
    client.chat("第二问")
    client.chat("第三问")

    assert sleeps and sleeps[0] > 0
