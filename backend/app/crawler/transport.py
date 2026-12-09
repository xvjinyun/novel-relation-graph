from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


class CrawlerError(RuntimeError):
    """采集层异常基类。"""


class FetchError(CrawlerError):
    """单次 HTTP 请求失败（网络异常或非 2xx 状态码）。"""

    def __init__(self, url: str, message: str, *, status: int | None = None) -> None:
        super().__init__(f"{url}: {message}")
        self.url = url
        self.message = message
        self.status = status


class RobotsDenied(CrawlerError):
    """目标路径被 robots.txt 的 Disallow 规则覆盖，请求未被发出。"""

    def __init__(self, url: str) -> None:
        super().__init__(f"{url}: 被 robots.txt 禁止抓取")
        self.url = url


@dataclass(frozen=True)
class Response:
    """与具体 HTTP 库解耦的响应对象。"""

    url: str
    status: int
    text: str
    headers: Mapping[str, str] | None = None


class HttpTransport:
    """出站请求的最小接口，测试用假实现即可替换真实网络。"""

    def get(self, url: str, *, timeout: float | None = None) -> Response:  # pragma: no cover
        raise NotImplementedError


class RequestsTransport(HttpTransport):
    """基于 requests 的真实传输实现。"""

    def __init__(self, *, user_agent: str, timeout: float = 10.0) -> None:
        import requests

        self._requests = requests
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent})

    def get(self, url: str, *, timeout: float | None = None) -> Response:
        try:
            raw = self._session.get(url, timeout=timeout or self._timeout, allow_redirects=True)
        except self._requests.RequestException as exc:
            raise FetchError(url, f"请求异常：{exc}") from exc
        if not raw.encoding or raw.encoding.lower() == "iso-8859-1":
            raw.encoding = raw.apparent_encoding or "utf-8"
        return Response(
            url=str(raw.url),
            status=raw.status_code,
            text=raw.text,
            headers=dict(raw.headers),
        )

    def close(self) -> None:
        self._session.close()
