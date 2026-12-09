from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup, Tag

DEFAULT_SELECTORS_PATH = Path(__file__).resolve().parent / "resources" / "default_selectors.json"

_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BLANKS = re.compile(r"[ \t]+")
_MULTI_NEWLINE = re.compile(r"\n{3,}")

_FALLBACK_CONFIG = {
    "content_selectors": ["article", "#content", ".content", ".chapter-content"],
    "title_selectors": ["h1", ".chapter-title", "#chapter-title"],
    "noise_tags": ["script", "style", "nav", "footer", "aside", "header", "form", "iframe"],
    "noise_selectors": [".ad", ".ads", ".advert", ".comment", ".comments", ".share"],
    "min_content_chars": 50,
}


def normalize_text(text: str) -> str:
    """统一全角半角、剔除不可见字符、折叠空白与多余空行。"""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u3000", " ")
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub("", text)
    lines = [_BLANKS.sub(" ", line).strip() for line in text.split("\n")]
    return _MULTI_NEWLINE.sub("\n\n", "\n".join(line for line in lines if line)).strip()


@dataclass(frozen=True)
class SelectorConfig:
    """站点无关的抽取规则，默认值来自 resources/default_selectors.json。"""

    content_selectors: tuple[str, ...]
    title_selectors: tuple[str, ...]
    noise_tags: tuple[str, ...]
    noise_selectors: tuple[str, ...]
    min_content_chars: int = 50

    @classmethod
    def from_mapping(cls, data: dict) -> SelectorConfig:
        merged = {**_FALLBACK_CONFIG, **data}
        return cls(
            content_selectors=tuple(merged["content_selectors"]),
            title_selectors=tuple(merged["title_selectors"]),
            noise_tags=tuple(merged["noise_tags"]),
            noise_selectors=tuple(merged["noise_selectors"]),
            min_content_chars=int(merged["min_content_chars"]),
        )

    @classmethod
    def load(cls, path: str | Path | None = None) -> SelectorConfig:
        target = Path(path) if path else DEFAULT_SELECTORS_PATH
        if not target.exists():
            return cls.from_mapping({})
        with target.open(encoding="utf-8") as handle:
            return cls.from_mapping(json.load(handle))


@dataclass(frozen=True)
class ExtractedContent:
    """一次正文抽取的结果，``ok=False`` 时 ``reason`` 说明失败原因。"""

    ok: bool
    title: str = ""
    text: str = ""
    reason: str | None = None
    length: int = 0
    warnings: tuple[str, ...] = field(default_factory=tuple)


class ContentExtractor:
    """基于 BeautifulSoup 的正文定位、噪音移除与文本规范化。"""

    def __init__(
        self,
        config: SelectorConfig | None = None,
        *,
        min_content_chars: int | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._config = config or SelectorConfig.load()
        self._min_chars = (
            self._config.min_content_chars if min_content_chars is None else min_content_chars
        )
        if self._min_chars < 0:
            raise ValueError("min_content_chars 不能为负数")
        self._logger = logger or logging.getLogger(__name__)

    @property
    def min_content_chars(self) -> int:
        return self._min_chars

    def extract(
        self,
        html: str,
        *,
        url: str = "",
        title_hint: str | None = None,
    ) -> ExtractedContent:
        where = url or "<未知 URL>"
        if not html or not html.strip():
            self._logger.warning("正文抽取失败：HTML 为空，url=%s", where)
            return ExtractedContent(ok=False, reason="empty_html")

        soup = BeautifulSoup(html, "html.parser")
        self._strip_noise(soup)
        title = self._extract_title(soup, title_hint)
        node = self._pick(soup, self._config.content_selectors)
        if node is None:
            node = soup.body or soup
        text = normalize_text(node.get_text("\n"))
        length = len(text)

        if length < self._min_chars:
            self._logger.warning(
                "正文抽取失败：正文仅 %s 字，低于阈值 %s，url=%s",
                length,
                self._min_chars,
                where,
            )
            return ExtractedContent(
                ok=False, title=title, text=text, reason="content_too_short", length=length
            )
        if not title:
            self._logger.warning("正文抽取失败：未识别到章节标题，url=%s", where)
            return ExtractedContent(
                ok=False, title="", text=text, reason="missing_title", length=length
            )
        return ExtractedContent(ok=True, title=title, text=text, length=length)

    def _strip_noise(self, soup: BeautifulSoup) -> None:
        for tag in self._config.noise_tags:
            for node in soup.find_all(tag):
                node.decompose()
        for selector in self._config.noise_selectors:
            for node in soup.select(selector):
                node.decompose()

    def _extract_title(self, soup: BeautifulSoup, title_hint: str | None) -> str:
        for selector in self._config.title_selectors:
            node = soup.select_one(selector)
            if isinstance(node, Tag):
                text = normalize_text(node.get_text(" "))
                if text:
                    return text
        if soup.title and soup.title.string:
            text = normalize_text(soup.title.string)
            if text:
                return re.split(r"\s*[-_|]\s*", text)[0].strip()
        return normalize_text(title_hint or "")

    @staticmethod
    def _pick(soup: BeautifulSoup, selectors: tuple[str, ...]) -> Tag | None:
        for selector in selectors:
            node = soup.select_one(selector)
            if isinstance(node, Tag) and node.get_text(strip=True):
                return node
        return None
