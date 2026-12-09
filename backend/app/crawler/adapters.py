from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from app.crawler.extract import ContentExtractor, ExtractedContent, SelectorConfig, normalize_text
from app.crawler.fetch import Fetcher


@dataclass(frozen=True)
class WorkRef:
    """目录页解析出的作品条目。"""

    title: str
    url: str
    author: str | None = None


@dataclass(frozen=True)
class ChapterRef:
    """章节列表解析出的章节条目，chapter_no 按页面顺序从 1 开始。"""

    chapter_no: int
    title: str
    url: str


class SiteAdapter(ABC):
    """站点适配器契约：新增站点只需实现/配置这两个方法，不改采集框架。"""

    name: ClassVar[str] = "site"

    @abstractmethod
    def list_works(self, fetcher: Fetcher) -> list[WorkRef]:
        """抓取作品目录页并解析出作品列表。"""

    @abstractmethod
    def fetch_chapter(self, fetcher: Fetcher, ref: ChapterRef) -> ExtractedContent:
        """抓取单个章节页并返回清洗后的正文。"""

    def list_chapters(self, fetcher: Fetcher, work: WorkRef) -> list[ChapterRef]:
        raise NotImplementedError(f"{type(self).__name__} 未实现 list_chapters")


@dataclass(frozen=True)
class SiteConfig:
    """声明式站点配置，对应 config/sites.json 中的一项。"""

    name: str
    base_url: str
    catalog_url: str
    work_item_selector: str
    chapter_item_selector: str
    adapter: str = "config"
    work_link_selector: str | None = None
    work_title_selector: str | None = None
    work_author_selector: str | None = None
    chapter_link_selector: str | None = None
    chapter_title_selector: str | None = None
    content_selector: str | None = None
    title_selector: str | None = None
    min_content_chars: int | None = None

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> SiteConfig:
        try:
            return cls(
                name=str(data["name"]),
                base_url=str(data["base_url"]),
                catalog_url=str(data["catalog_url"]),
                work_item_selector=str(data["work_item_selector"]),
                chapter_item_selector=str(data["chapter_item_selector"]),
                adapter=str(data.get("adapter") or "config"),
                work_link_selector=_opt_str(data.get("work_link_selector")),
                work_title_selector=_opt_str(data.get("work_title_selector")),
                work_author_selector=_opt_str(data.get("work_author_selector")),
                chapter_link_selector=_opt_str(data.get("chapter_link_selector")),
                chapter_title_selector=_opt_str(data.get("chapter_title_selector")),
                content_selector=_opt_str(data.get("content_selector")),
                title_selector=_opt_str(data.get("title_selector")),
                min_content_chars=(
                    None if data.get("min_content_chars") is None else int(data["min_content_chars"])
                ),
            )
        except KeyError as exc:
            raise ValueError(f"站点配置缺少必填字段：{exc.args[0]}") from exc

    def resolve(self, url: str) -> str:
        return urljoin(self.base_url, url)


def _opt_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def load_site_configs(path: str | Path) -> list[SiteConfig]:
    target = Path(path)
    with target.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    sites = payload.get("sites") if isinstance(payload, dict) else None
    if not isinstance(sites, list):
        raise ValueError(f"{target} 缺少 sites 列表")
    return [SiteConfig.from_mapping(item) for item in sites]


def find_site_config(configs: Iterable[SiteConfig], name: str) -> SiteConfig:
    for config in configs:
        if config.name == name:
            return config
    names = ", ".join(sorted(config.name for config in configs)) or "<空>"
    raise KeyError(f"未找到站点 {name!r}，可用站点：{names}")


ADAPTER_FACTORIES: dict[str, Callable[[SiteConfig], SiteAdapter]] = {}


def register_adapter(name: str) -> Callable[[Callable[[SiteConfig], SiteAdapter]], Callable]:
    """注册站点适配器工厂；新增站点类型时用它挂载，无需改动采集框架。"""

    def decorator(factory: Callable[[SiteConfig], SiteAdapter]) -> Callable:
        ADAPTER_FACTORIES[name] = factory
        return factory

    return decorator


def create_adapter(config: SiteConfig) -> SiteAdapter:
    factory = ADAPTER_FACTORIES.get(config.adapter, ConfigSiteAdapter)
    return factory(config)


@register_adapter("config")
class ConfigSiteAdapter(SiteAdapter):
    """由 JSON 配置驱动的通用适配器。"""

    name = "config"

    def __init__(self, config: SiteConfig, extractor: ContentExtractor | None = None) -> None:
        self._config = config
        self._extractor = extractor or self._build_extractor()

    @property
    def config(self) -> SiteConfig:
        return self._config

    def _build_extractor(self) -> ContentExtractor:
        config = self._config
        if not (config.content_selector or config.title_selector or config.min_content_chars):
            return ContentExtractor()
        base = SelectorConfig.load()
        return ContentExtractor(
            SelectorConfig(
                content_selectors=(
                    (config.content_selector,) if config.content_selector else base.content_selectors
                ),
                title_selectors=(
                    (config.title_selector,) if config.title_selector else base.title_selectors
                ),
                noise_tags=base.noise_tags,
                noise_selectors=base.noise_selectors,
                min_content_chars=config.min_content_chars or base.min_content_chars,
            )
        )

    def list_works(self, fetcher: Fetcher) -> list[WorkRef]:
        soup = self._soup(fetcher.get(self._config.resolve(self._config.catalog_url)).text)
        works: list[WorkRef] = []
        for item in soup.select(self._config.work_item_selector):
            href = self._href(item, self._config.work_link_selector)
            if not href:
                continue
            title = normalize_text(self._text_of(item, self._config.work_title_selector) or item.get_text(" "))
            if not title:
                continue
            author = self._text_of(item, self._config.work_author_selector)
            works.append(
                WorkRef(
                    title=title,
                    url=self._config.resolve(href),
                    author=normalize_text(author) if author else None,
                )
            )
        return works

    def list_chapters(self, fetcher: Fetcher, work: WorkRef) -> list[ChapterRef]:
        soup = self._soup(fetcher.get(work.url).text)
        chapters: list[ChapterRef] = []
        for index, item in enumerate(soup.select(self._config.chapter_item_selector), start=1):
            href = self._href(item, self._config.chapter_link_selector)
            if not href:
                continue
            title = normalize_text(self._text_of(item, self._config.chapter_title_selector) or item.get_text(" "))
            chapters.append(
                ChapterRef(
                    chapter_no=index,
                    title=title or f"第{index}节",
                    url=self._config.resolve(href),
                )
            )
        return chapters

    def fetch_chapter(self, fetcher: Fetcher, ref: ChapterRef) -> ExtractedContent:
        html = fetcher.get(ref.url).text
        return self._extractor.extract(html, url=ref.url, title_hint=ref.title)

    @staticmethod
    def _soup(html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "html.parser")

    def _href(self, item: Tag, selector: str | None) -> str | None:
        node = item if selector is None else item.select_one(selector)
        if node is None:
            return None
        href = node.get("href")
        return str(href).strip() if href else None

    def _text_of(self, item: Tag, selector: str | None) -> str | None:
        if selector is None:
            return None
        node = item.select_one(selector)
        return node.get_text(" ").strip() if node is not None else None
