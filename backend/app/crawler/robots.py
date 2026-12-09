from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from app.crawler.settings import DEFAULT_USER_AGENT
from app.crawler.transport import CrawlerError, HttpTransport

DEFAULT_ROBOTS_TTL_SECONDS = 86_400.0


class RobotsChecker:
    """robots.txt 校验器。

    解析结果按 ``scheme://host/robots.txt`` 缓存，超过 TTL 后重新抓取。
    robots.txt 不存在（4xx）或不可达时按默认放行处理，并记录告警日志。
    """

    def __init__(
        self,
        transport: HttpTransport,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        ttl_seconds: float = DEFAULT_ROBOTS_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        logger: logging.Logger | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds 必须为正数")
        self._transport = transport
        self._user_agent = user_agent
        self._ttl = float(ttl_seconds)
        self._clock = clock
        self._logger = logger or logging.getLogger(__name__)
        self._cache: dict[str, tuple[float, RobotFileParser | None]] = {}
        self._lock = threading.Lock()

    @property
    def user_agent(self) -> str:
        return self._user_agent

    @staticmethod
    def robots_url(url: str) -> str:
        parts = urlsplit(url)
        if not parts.scheme or not parts.netloc:
            raise ValueError(f"URL 缺少 scheme 或 host：{url!r}")
        return f"{parts.scheme}://{parts.netloc}/robots.txt"

    def _load(self, robots_url: str) -> RobotFileParser | None:
        try:
            response = self._transport.get(robots_url)
        except (CrawlerError, OSError, ValueError) as exc:
            self._logger.warning(
                "robots.txt 不可达，按默认放行策略处理：%s（%s）", robots_url, exc
            )
            return None
        if response.status >= 400:
            self._logger.warning(
                "robots.txt 返回 HTTP %s，按默认放行策略处理：%s", response.status, robots_url
            )
            return None
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser

    def _parser_for(self, url: str) -> RobotFileParser | None:
        robots_url = self.robots_url(url)
        now = self._clock()
        with self._lock:
            cached = self._cache.get(robots_url)
            if cached is not None and now < cached[0]:
                return cached[1]
        parser = self._load(robots_url)
        with self._lock:
            self._cache[robots_url] = (self._clock() + self._ttl, parser)
        return parser

    def allowed(self, url: str) -> bool:
        """判断 URL 是否允许抓取；被禁止时记录理由并返回 False。"""
        parser = self._parser_for(url)
        if parser is None:
            return True
        if parser.can_fetch(self._user_agent, url):
            return True
        self._logger.warning(
            "robots.txt 的 Disallow 规则覆盖该路径，拒绝抓取：%s（User-Agent: %s）",
            url,
            self._user_agent,
        )
        return False

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
