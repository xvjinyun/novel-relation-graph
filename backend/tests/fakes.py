from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from app.crawler.adapters import ChapterRef, SiteConfig, WorkRef
from app.crawler.extract import ExtractedContent
from app.crawler.fetch import Fetcher
from app.crawler.settings import CrawlerSettings
from app.crawler.transport import FetchError, Response

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "site"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def example_site_config(**overrides: object) -> SiteConfig:
    return SiteConfig.from_mapping(site_config_dict(**overrides))


def site_config_dict(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "name": "example",
        "base_url": "https://example.org",
        "catalog_url": "/books",
        "work_item_selector": ".book-item",
        "work_link_selector": "a",
        "work_title_selector": ".book-title",
        "work_author_selector": ".book-author",
        "chapter_item_selector": ".chapter-list a",
        "content_selector": "#chapter-content",
        "title_selector": "h1",
        "min_content_chars": 50,
    }
    data.update(overrides)
    return data


def make_fetcher(transport: FakeTransport, *, max_attempts: int = 3) -> Fetcher:
    settings = CrawlerSettings(
        delay_seconds=0.0, backoff_seconds=0.0, max_attempts=max_attempts
    )
    return Fetcher(transport, settings=settings, sleep=lambda seconds: None)


def site_transport() -> FakeTransport:
    """把本地 HTML 夹具挂到示例站点的 URL 上，全程不发起真实网络请求。"""
    transport = FakeTransport(robots_text="User-agent: *\nAllow: /\n")
    transport.route("https://example.org/books", text=fixture("catalog.html"))
    transport.route("https://example.org/book/1", text=fixture("work-1.html"))
    transport.route("https://example.org/book/2", text=fixture("work-1.html"))
    for no in (1, 2, 3):
        transport.route(
            f"https://example.org/book/1/chapter/{no}.html",
            text=fixture(f"chapter-{no}.html"),
        )
    return transport


class MemoryStore:
    """内存版 ChapterStore，用于采集编排测试。"""

    def __init__(self) -> None:
        self.works: list[WorkRef] = []
        self.chapters: dict[tuple[int, int], ExtractedContent] = {}

    def save_work(self, ref: WorkRef) -> int:
        self.works.append(ref)
        return len(self.works)

    def save_chapter(
        self, work_id: int, ref: ChapterRef, content: ExtractedContent, *, force: bool = False
    ) -> str:
        key = (work_id, ref.chapter_no)
        if key in self.chapters:
            if not force:
                return "skipped"
            self.chapters[key] = content
            return "updated"
        self.chapters[key] = content
        return "added"

    @property
    def chapter_numbers(self) -> list[int]:
        return sorted(number for _, number in self.chapters)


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
