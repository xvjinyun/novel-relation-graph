from __future__ import annotations

import threading
import time

import pytest

from app.crawler.ratelimit import RateLimiter


def test_five_requests_to_same_domain_take_at_least_four_seconds():
    limiter = RateLimiter(1.0)
    start = time.perf_counter()
    for _ in range(5):
        limiter.wait("http://example.com/book/1")
    elapsed = time.perf_counter() - start
    assert elapsed >= 4.0, f"5 次同域名请求耗时 {elapsed:.2f}s，未达到 4 秒下限"


def test_different_domains_are_timed_independently():
    now = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    limiter = RateLimiter(1.0, clock=clock, sleep=sleep)
    limiter.wait("http://a.com/1")
    slot_b = limiter.wait("http://b.com/1")
    assert slot_b == 0.0

    slot_a = limiter.wait("http://a.com/2")
    assert slot_a >= 1.0


def test_concurrent_waiters_are_serialized_per_domain():
    limiter = RateLimiter(0.05)
    slots: list[float] = []
    guard = threading.Lock()

    def worker() -> None:
        slot = limiter.wait("http://example.com/page")
        with guard:
            slots.append(slot)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    slots.sort()
    assert len(slots) == 5
    gaps = [later - earlier for earlier, later in zip(slots, slots[1:], strict=False)]
    assert min(gaps) >= 0.015, f"并发场景下请求间隔过短：{gaps}"


def test_delay_must_not_be_negative():
    with pytest.raises(ValueError, match="delay_seconds"):
        RateLimiter(-0.1)


def test_domain_of_normalizes_host_and_keeps_port():
    assert RateLimiter.domain_of("HTTP://Example.COM:8080/a/b") == "example.com:8080"
    assert RateLimiter.domain_of("https://example.com/a") == "example.com"
    assert RateLimiter.domain_of("file:///tmp/a.html") == ""


def test_reset_allows_immediate_request():
    now = [0.0]
    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=lambda seconds: None)
    limiter.wait("http://a.com/1")
    limiter.reset("a.com")
    now[0] = 0.0
    assert limiter.wait("http://a.com/2") == 0.0
