"""大模型 HTTP 客户端：鉴权、超时、调用限流、失败重试。

设计要点：
- **不抛裸异常给上层**：未配置 → LLMNotConfigured；重试耗尽 → LLMUnavailable，
  接口层据此返回 503 与可读提示，其余页面不受影响。
- **重试策略**：仅对「超时 / 429 / 5xx / 空响应」重试，最多 `max_attempts` 次（默认 3），
  退避为 `backoff * attempt`；4xx（如鉴权失败）不重试，避免无意义计费。
- **限流**：按滑动 60 秒窗口限制每分钟请求数，超出时等待至窗口释放。
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from typing import Any

import httpx

from app.ai.config import LLMSettings


class LLMError(RuntimeError):
    """大模型调用相关异常基类。"""


class LLMNotConfigured(LLMError):
    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__("大模型未配置，缺少环境变量：" + "、".join(missing))


class LLMUnavailable(LLMError):
    """模型不可用（超时、错误码、重试耗尽）。

    `attempts` 记录实际重试次数（仅在重试耗尽时有值），用于生成「已重试 N 次」文案，
    避免把次数写死在提示语里。
    """

    def __init__(self, message: str = "大模型服务暂时不可用", *, attempts: int | None = None):
        self.attempts = attempts
        super().__init__(message)


class _Retryable(Exception):
    """内部使用：标记可重试的失败。"""


class LLMClient:
    def __init__(
        self,
        settings: LLMSettings | None = None,
        *,
        http_client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.settings = settings or LLMSettings.from_env()
        self._http = http_client
        # 未注入客户端时复用同一个 httpx.Client：整本摘要要调用上百次，
        # 每次新建且不关闭会不断堆积连接与socket。
        self._owned_http: httpx.Client | None = None
        self._sleep = sleep
        self._clock = clock
        self._calls: deque[float] = deque()

    # ------------------------------------------------------------------ 对外
    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        settings = self.settings
        if not settings.configured:
            raise LLMNotConfigured(settings.missing_fields())

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": settings.model,
            "messages": messages,
            "temperature": settings.temperature if temperature is None else temperature,
            "max_tokens": settings.max_tokens if max_tokens is None else max_tokens,
        }

        last_error: Exception | None = None
        for attempt in range(1, settings.max_attempts + 1):
            self._throttle()
            try:
                return self._post(payload)
            except _Retryable as exc:
                last_error = exc
                if attempt < settings.max_attempts:
                    self._sleep(settings.backoff_seconds * attempt)
        raise LLMUnavailable(
            f"大模型连续 {settings.max_attempts} 次调用失败：{last_error}",
            attempts=settings.max_attempts,
        )

    def close(self) -> None:
        """释放内部持有的连接池（注入的 client 由调用方负责关闭）。"""

        if self._owned_http is not None:
            self._owned_http.close()
            self._owned_http = None

    def __enter__(self) -> LLMClient:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------------ 内部
    def _throttle(self) -> None:
        """滑动 60 秒窗口限流；超限时等待窗口内最早一次调用过期。"""

        limit = self.settings.max_requests_per_minute
        now = self._clock()
        while self._calls and now - self._calls[0] >= 60:
            self._calls.popleft()
        if len(self._calls) >= limit:
            wait_for = 60 - (now - self._calls[0])
            if wait_for > 0:
                self._sleep(wait_for)
                now = self._clock()
            self._calls.popleft()
        self._calls.append(now)

    def _http_client(self) -> httpx.Client:
        """返回可复用的客户端；只有第一次调用时创建。"""

        if self._http is not None:
            return self._http
        if self._owned_http is None:
            self._owned_http = httpx.Client(timeout=self.settings.timeout_seconds)
        return self._owned_http

    def _post(self, payload: dict[str, Any]) -> str:
        settings = self.settings
        url = f"{settings.api_base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        }
        client = self._http_client()
        try:
            response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise _Retryable(f"调用超时：{exc}") from exc
        except httpx.HTTPError as exc:
            raise _Retryable(f"网络错误：{exc}") from exc

        if response.status_code in (429,) or response.status_code >= 500:
            raise _Retryable(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise LLMUnavailable(
                f"大模型返回错误 HTTP {response.status_code}：{_short(response.text)}"
            )

        content = _extract_content(response.json())
        if not content:
            raise _Retryable("模型返回空内容")
        return content


def _extract_content(body: dict[str, Any]) -> str:
    """兼容 OpenAI chat/completions 响应结构。"""

    choices = body.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "".join(parts).strip()
    return ""


def _short(text: str, limit: int = 160) -> str:
    text = (text or "").replace("\n", " ").strip()
    return text[:limit]
