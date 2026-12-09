from __future__ import annotations

import logging
import time
from collections.abc import Callable

from app.crawler.ratelimit import RateLimiter
from app.crawler.robots import RobotsChecker
from app.crawler.settings import CrawlerSettings
from app.crawler.transport import FetchError, HttpTransport, Response, RobotsDenied

RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


class Fetcher:
    """所有出站请求的唯一入口。

    请求链路固定为：robots.txt 校验 → 域名限速 → 发起请求 → 失败重试（指数退避）。
    采集器、CLI 与测试都只能通过本类发起请求，无法绕过合规校验。
    """

    def __init__(
        self,
        transport: HttpTransport,
        *,
        settings: CrawlerSettings | None = None,
        robots: RobotsChecker | None = None,
        limiter: RateLimiter | None = None,
        sleep: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        self._settings = settings or CrawlerSettings.from_env()
        self._transport = transport
        self._logger = logger or logging.getLogger(__name__)
        self._sleep = sleep
        self._limiter = limiter or RateLimiter(self._settings.delay_seconds)
        self._robots = robots or RobotsChecker(
            transport,
            user_agent=self._settings.user_agent,
            ttl_seconds=self._settings.robots_ttl_seconds,
            logger=self._logger,
        )

    @property
    def settings(self) -> CrawlerSettings:
        return self._settings

    @property
    def robots(self) -> RobotsChecker:
        return self._robots

    def allowed(self, url: str) -> bool:
        return self._robots.allowed(url)

    def get(self, url: str, *, check_robots: bool = True) -> Response:
        """抓取单个 URL；被 robots 禁止时直接抛 RobotsDenied，不发出目标请求。"""
        if check_robots and not self._robots.allowed(url):
            raise RobotsDenied(url)
        return self._request(url)

    def _request(self, url: str) -> Response:
        attempts = self._settings.max_attempts
        last_error: FetchError | None = None
        for attempt in range(1, attempts + 1):
            self._limiter.wait(url)
            try:
                response = self._transport.get(url, timeout=self._settings.timeout_seconds)
            except FetchError as exc:
                last_error = exc
            else:
                if response.status < 400:
                    return response
                last_error = FetchError(url, f"HTTP {response.status}", status=response.status)
                if response.status not in RETRYABLE_STATUS:
                    raise last_error
            if attempt < attempts:
                backoff = self._settings.backoff_seconds * (2 ** (attempt - 1))
                self._logger.warning(
                    "第 %s/%s 次请求失败，%.1f 秒后重试：%s（%s）",
                    attempt,
                    attempts,
                    backoff,
                    url,
                    last_error.message if last_error else "未知错误",
                )
                if backoff > 0:
                    self._sleep(backoff)
        message = last_error.message if last_error else "未知错误"
        raise FetchError(url, f"已尝试 {attempts} 次仍失败：{message}", status=last_error.status if last_error else None)

    def close(self) -> None:
        close = getattr(self._transport, "close", None)
        if callable(close):
            close()
