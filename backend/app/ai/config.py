"""大模型配置（全部来自环境变量，与 .env.example 一致）。"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_BACKOFF_SECONDS = 1.0
DEFAULT_MAX_REQUESTS_PER_MINUTE = 20


def _as_float(value: str | None, default: float) -> float:
    try:
        parsed = float(value) if value not in (None, "") else default
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def _as_int(value: str | None, default: int) -> int:
    try:
        parsed = int(value) if value not in (None, "") else default
    except ValueError:
        return default
    return parsed if parsed > 0 else default


@dataclass(frozen=True)
class LLMSettings:
    """大模型调用参数。

    `api_base` 需指向 OpenAI 兼容的 `/v1` 根路径（例如 https://api.example.com/v1），
    请求体为 `{model, messages, temperature, max_tokens}`。
    """

    api_base: str = ""
    api_key: str = ""
    model: str = ""
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    backoff_seconds: float = DEFAULT_BACKOFF_SECONDS
    max_requests_per_minute: int = DEFAULT_MAX_REQUESTS_PER_MINUTE
    temperature: float = 0.2
    max_tokens: int = 600

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LLMSettings:
        env = os.environ if env is None else env
        return cls(
            api_base=(env.get("LLM_API_BASE") or "").rstrip("/"),
            api_key=env.get("LLM_API_KEY") or "",
            model=env.get("LLM_MODEL") or "",
            timeout_seconds=_as_float(env.get("LLM_TIMEOUT_SECONDS"), DEFAULT_TIMEOUT_SECONDS),
            max_attempts=_as_int(env.get("LLM_MAX_ATTEMPTS"), DEFAULT_MAX_ATTEMPTS),
            backoff_seconds=_as_float(env.get("LLM_BACKOFF_SECONDS"), DEFAULT_BACKOFF_SECONDS),
            max_requests_per_minute=_as_int(
                env.get("LLM_MAX_REQUESTS_PER_MINUTE"), DEFAULT_MAX_REQUESTS_PER_MINUTE
            ),
            temperature=float(env.get("LLM_TEMPERATURE") or 0.2),
            max_tokens=_as_int(env.get("LLM_MAX_TOKENS"), 600),
        )

    @property
    def configured(self) -> bool:
        return not self.missing_fields()

    def missing_fields(self) -> list[str]:
        """返回缺失的环境变量名，用于生成「配置缺失」提示。"""

        missing: list[str] = []
        if not self.api_base:
            missing.append("LLM_API_BASE")
        if not self.api_key:
            missing.append("LLM_API_KEY")
        if not self.model:
            missing.append("LLM_MODEL")
        return missing
