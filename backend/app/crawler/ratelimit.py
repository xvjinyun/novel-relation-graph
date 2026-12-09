from __future__ import annotations

import threading
import time
from collections.abc import Callable
from urllib.parse import urlsplit

DEFAULT_DELAY_SECONDS = 1.0


class RateLimiter:
    """按域名维度的请求限速器。

    同一域名的两次请求之间至少间隔 ``delay_seconds`` 秒；不同域名各自独立计时，
    互不阻塞。每个域名一把锁，多线程并发调用时不会产生竞态。
    """

    def __init__(
        self,
        delay_seconds: float = DEFAULT_DELAY_SECONDS,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if delay_seconds < 0:
            raise ValueError("delay_seconds 不能为负数")
        self._delay = float(delay_seconds)
        self._clock = clock
        self._sleep = sleep
        self._last_request: dict[str, float] = {}
        self._domain_locks: dict[str, threading.Lock] = {}
        self._registry_lock = threading.Lock()

    @property
    def delay_seconds(self) -> float:
        return self._delay

    @staticmethod
    def domain_of(url: str) -> str:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if not host:
            return ""
        if parts.port:
            return f"{host}:{parts.port}"
        return host

    def _lock_for(self, domain: str) -> threading.Lock:
        with self._registry_lock:
            lock = self._domain_locks.get(domain)
            if lock is None:
                lock = threading.Lock()
                self._domain_locks[domain] = lock
            return lock

    def wait(self, url: str) -> float:
        """阻塞至该域名允许发起下一次请求，返回本次请求的时间戳。"""
        domain = self.domain_of(url)
        if not domain:
            return self._clock()
        with self._lock_for(domain):
            last = self._last_request.get(domain)
            now = self._clock()
            if last is not None:
                remaining = self._delay - (now - last)
                if remaining > 0:
                    self._sleep(remaining)
            slot = self._clock()
            self._last_request[domain] = slot
            return slot

    def reset(self, domain: str | None = None) -> None:
        with self._registry_lock:
            if domain is None:
                self._last_request.clear()
            else:
                self._last_request.pop(domain, None)
