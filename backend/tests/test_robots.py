from __future__ import annotations

import logging

import pytest

from app.crawler.robots import RobotsChecker
from app.crawler.transport import FetchError
from fakes import FakeTransport

ROBOTS = "User-agent: *\nDisallow: /book/\n"


def test_disallowed_path_is_rejected_and_logged(caplog: pytest.LogCaptureFixture):
    transport = FakeTransport(robots_text=ROBOTS)
    checker = RobotsChecker(transport, user_agent="novel-graph-bot/0.1")

    with caplog.at_level(logging.WARNING):
        allowed = checker.allowed("http://example.com/book/42")

    assert allowed is False
    assert "Disallow" in caplog.text
    assert transport.target_requests == []


def test_allowed_path_passes():
    transport = FakeTransport(robots_text=ROBOTS)
    checker = RobotsChecker(transport)
    assert checker.allowed("http://example.com/open/42") is True


def test_missing_robots_defaults_to_allow_with_warning(caplog: pytest.LogCaptureFixture):
    transport = FakeTransport(robots_status=404)
    checker = RobotsChecker(transport)

    with caplog.at_level(logging.WARNING):
        allowed = checker.allowed("http://example.com/book/1")

    assert allowed is True
    assert "默认放行" in caplog.text


def test_unreachable_robots_defaults_to_allow_with_warning(caplog: pytest.LogCaptureFixture):
    transport = FakeTransport(robots_error=FetchError("http://example.com/robots.txt", "超时"))
    checker = RobotsChecker(transport)

    with caplog.at_level(logging.WARNING):
        allowed = checker.allowed("http://example.com/book/1")

    assert allowed is True
    assert "不可达" in caplog.text


def test_robots_result_is_cached_until_ttl_expires():
    now = [1000.0]
    transport = FakeTransport(robots_text=ROBOTS)
    checker = RobotsChecker(transport, ttl_seconds=60, clock=lambda: now[0])

    checker.allowed("http://example.com/book/1")
    checker.allowed("http://example.com/book/2")
    assert transport.requested("http://example.com/robots.txt") == 1

    now[0] += 61
    checker.allowed("http://example.com/book/3")
    assert transport.requested("http://example.com/robots.txt") == 2


def test_robots_url_requires_scheme_and_host():
    checker = RobotsChecker(FakeTransport())
    with pytest.raises(ValueError, match="scheme"):
        checker.robots_url("/book/1")


def test_robots_ttl_must_be_positive():
    with pytest.raises(ValueError, match="ttl_seconds"):
        RobotsChecker(FakeTransport(), ttl_seconds=0)
