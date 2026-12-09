from __future__ import annotations

from urllib.parse import urlsplit

from app.crawler.transport import FetchError, Response


class FakeTransport:
    """测试用传输层：不发起真实网络请求，可配置任意响应或异常。"""

    def __init__(
        self,
        *,
        robots_text: str | None = None,
        robots_status: int = 200,
        robots_error: Exception | None = None,
    ) -> None:
        self.robots_text = robots_text
        self.robots_status = robots_status
        self.robots_error = robots_error
        self.routes: dict[str, Response | Exception] = {}
        self.sequences: dict[str, list[Response | Exception]] = {}
        self.requests: list[str] = []

    def route(self, url: str, *, status: int = 200, text: str = "") -> None:
        self.routes[url] = Response(url=url, status=status, text=text)

    def fail(self, url: str, error: Exception | None = None) -> None:
        self.routes[url] = error or FetchError(url, "模拟网络故障")

    def sequence(self, url: str, *items: Response | Exception) -> None:
        """按顺序返回多个响应/异常，用于验证重试逻辑。"""
        self.sequences[url] = list(items)

    def requested(self, url: str) -> int:
        return self.requests.count(url)

    @property
    def target_requests(self) -> list[str]:
        return [url for url in self.requests if urlsplit(url).path != "/robots.txt"]

    def get(self, url: str, *, timeout: float | None = None) -> Response:
        self.requests.append(url)
        if urlsplit(url).path == "/robots.txt":
            if self.robots_error is not None:
                raise self.robots_error
            if self.robots_text is None:
                return Response(url=url, status=self.robots_status, text="")
            return Response(url=url, status=200, text=self.robots_text)
        sequence = self.sequences.get(url)
        if sequence:
            item = sequence.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        target = self.routes.get(url)
        if isinstance(target, Exception):
            raise target
        if target is None:
            raise FetchError(url, "测试未配置该 URL 的响应")
        return target
