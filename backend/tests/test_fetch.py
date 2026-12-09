from __future__ import annotations

import pytest

from app.crawler.fetch import Fetcher
from app.crawler.settings import CrawlerSettings
from app.crawler.transport import FetchError, Response, RobotsDenied
from fakes import FakeTransport

ROBOTS = "User-agent: *\nDisallow: /secret/\n"
PAGE = "http://example.com/book/1"


def make_fetcher(transport: FakeTransport, *, max_attempts: int = 3) -> Fetcher:
    settings = CrawlerSettings(
        delay_seconds=0.0,
        backoff_seconds=0.0,
        max_attempts=max_attempts,
    )
    return Fetcher(transport, settings=settings, sleep=lambda seconds: None)


def test_robots_denied_raises_before_target_request():
    transport = FakeTransport(robots_text=ROBOTS)
    fetcher = make_fetcher(transport)

    with pytest.raises(RobotsDenied):
        fetcher.get("http://example.com/secret/1")

    assert transport.target_requests == []


def test_retry_until_success_within_max_attempts():
    transport = FakeTransport(robots_text=ROBOTS)
    transport.sequence(
        PAGE,
        FetchError(PAGE, "模拟超时"),
        FetchError(PAGE, "模拟超时"),
        Response(url=PAGE, status=200, text="正文"),
    )

    response = make_fetcher(transport).get(PAGE)

    assert response.status == 200
    assert transport.requested(PAGE) == 3


def test_retry_gives_up_after_three_attempts():
    transport = FakeTransport(robots_text=ROBOTS)
    transport.route(PAGE, status=503)

    with pytest.raises(FetchError) as excinfo:
        make_fetcher(transport).get(PAGE)

    assert excinfo.value.status == 503
    assert transport.requested(PAGE) == 3


def test_non_retryable_client_error_is_not_retried():
    transport = FakeTransport(robots_text=ROBOTS)
    transport.route(PAGE, status=404)

    with pytest.raises(FetchError) as excinfo:
        make_fetcher(transport).get(PAGE)

    assert excinfo.value.status == 404
    assert transport.requested(PAGE) == 1


def test_requests_carry_configured_user_agent():
    settings = CrawlerSettings.from_env({"CRAWLER_USER_AGENT": "custom-bot/9"})
    transport = FakeTransport(robots_text=ROBOTS)
    fetcher = Fetcher(transport, settings=settings, sleep=lambda seconds: None)
    assert fetcher.settings.user_agent == "custom-bot/9"
    assert fetcher.robots.user_agent == "custom-bot/9"


def test_settings_defaults_and_validation():
    settings = CrawlerSettings.from_env({})
    assert settings.delay_seconds == 1.0
    assert settings.max_attempts == 3
    assert settings.min_content_chars == 50

    with pytest.raises(ValueError, match="CRAWLER_DELAY_SECONDS"):
        CrawlerSettings.from_env({"CRAWLER_DELAY_SECONDS": "一秒"})
    with pytest.raises(ValueError, match="delay_seconds"):
        CrawlerSettings(delay_seconds=-1)
    with pytest.raises(ValueError, match="max_attempts"):
        CrawlerSettings(max_attempts=0)


def test_delay_from_env_is_applied_to_limiter():
    settings = CrawlerSettings.from_env({"CRAWLER_DELAY_SECONDS": "2.5"})
    fetcher = Fetcher(FakeTransport(robots_text=ROBOTS), settings=settings)
    assert fetcher._limiter.delay_seconds == 2.5
