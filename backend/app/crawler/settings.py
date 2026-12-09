from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_USER_AGENT = "novel-graph-bot/0.1"


def _read_float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"环境变量 {name} 必须是数字，当前值：{raw!r}") from exc


def _read_int(env: Mapping[str, str], name: str, default: int) -> int:
    return int(_read_float(env, name, float(default)))


@dataclass(frozen=True)
class CrawlerSettings:
    """采集层配置，全部可通过环境变量覆盖。

    变量名与含义：
      CRAWLER_DELAY_SECONDS       同一域名两次请求的最小间隔，默认 1.0 秒
      CRAWLER_USER_AGENT          自定义 User-Agent，默认 novel-graph-bot/0.1
      CRAWLER_ROBOTS_TTL_SECONDS  robots.txt 缓存有效期，默认 24 小时
      CRAWLER_TIMEOUT_SECONDS     单次请求超时，默认 10 秒
      CRAWLER_MAX_ATTEMPTS        单个 URL 的最大尝试次数（含首次），默认 3
      CRAWLER_BACKOFF_SECONDS     指数退避基数，默认 1.0 秒
      CRAWLER_MIN_CONTENT_CHARS   正文最短字数阈值，默认 50
    """

    delay_seconds: float = 1.0
    user_agent: str = DEFAULT_USER_AGENT
    robots_ttl_seconds: float = 86_400.0
    timeout_seconds: float = 10.0
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    min_content_chars: int = 50

    def __post_init__(self) -> None:
        if self.delay_seconds < 0:
            raise ValueError("delay_seconds 不能为负数，robots.txt 要求限速不低于 1 秒")
        if self.robots_ttl_seconds <= 0:
            raise ValueError("robots_ttl_seconds 必须为正数")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds 必须为正数")
        if self.max_attempts < 1:
            raise ValueError("max_attempts 至少为 1")
        if self.backoff_seconds < 0:
            raise ValueError("backoff_seconds 不能为负数")
        if self.min_content_chars < 0:
            raise ValueError("min_content_chars 不能为负数")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> CrawlerSettings:
        env = os.environ if environ is None else environ
        user_agent = (env.get("CRAWLER_USER_AGENT") or "").strip() or DEFAULT_USER_AGENT
        return cls(
            delay_seconds=_read_float(env, "CRAWLER_DELAY_SECONDS", cls.delay_seconds),
            user_agent=user_agent,
            robots_ttl_seconds=_read_float(
                env, "CRAWLER_ROBOTS_TTL_SECONDS", cls.robots_ttl_seconds
            ),
            timeout_seconds=_read_float(env, "CRAWLER_TIMEOUT_SECONDS", cls.timeout_seconds),
            max_attempts=_read_int(env, "CRAWLER_MAX_ATTEMPTS", cls.max_attempts),
            backoff_seconds=_read_float(env, "CRAWLER_BACKOFF_SECONDS", cls.backoff_seconds),
            min_content_chars=_read_int(env, "CRAWLER_MIN_CONTENT_CHARS", cls.min_content_chars),
        )
