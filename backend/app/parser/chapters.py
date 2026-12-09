from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.crawler.extract import normalize_text

CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}

MAX_TITLE_LENGTH = 80


@lru_cache(maxsize=64)
def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern)


def chinese_to_int(text: str) -> int | None:
    """把「一百二十」这类中文数字转成整数，无法解析时返回 None。"""
    if not text:
        return None
    total = 0
    current = 0
    for char in text:
        if char in CN_DIGITS:
            current = CN_DIGITS[char]
        elif char in CN_UNITS:
            unit = CN_UNITS[char]
            total += (current or 1) * unit
            current = 0
        else:
            return None
    return total + current


@dataclass(frozen=True)
class ChapterRule:
    """一条章节标题规则；pattern 必须带命名分组，默认取 num 作为声明序号。"""

    name: str
    pattern: str
    number_group: str = "num"
    parser: Callable[[str], int | None] = chinese_to_int

    @property
    def compiled(self) -> re.Pattern[str]:
        return _compile(self.pattern)

    def parse(self, line: str) -> int | None:
        match = self.compiled.match(line)
        if match is None:
            return None
        raw = match.groupdict().get(self.number_group)
        return self.parser(raw) if raw else None


DEFAULT_RULES: tuple[ChapterRule, ...] = (
    ChapterRule(
        name="章回体-中文回",
        pattern=r"^第(?P<num>[一二三四五六七八九十百千零〇两]+)回[ 　\t、.．:：]*(?P<title>.*)$",
    ),
    ChapterRule(
        name="章回体-中文章",
        pattern=r"^第(?P<num>[一二三四五六七八九十百千零〇两]+)章[ 　\t、.．:：]*(?P<title>.*)$",
    ),
    ChapterRule(
        name="阿拉伯章",
        pattern=r"^第\s*(?P<num>\d{1,4})\s*章[ 　\t、.．:：]*(?P<title>.*)$",
        parser=lambda raw: int(raw),
    ),
    ChapterRule(
        name="阿拉伯回",
        pattern=r"^第\s*(?P<num>\d{1,4})\s*回[ 　\t、.．:：]*(?P<title>.*)$",
        parser=lambda raw: int(raw),
    ),
    ChapterRule(
        name="纯数字编号",
        pattern=r"^(?P<num>\d{1,4})[、.．]?[ 　\t]*(?P<title>\S.*)$",
        parser=lambda raw: int(raw),
    ),
)


def load_rules(path: str | Path) -> list[ChapterRule]:
    """从 JSON 配置追加自定义标题规则：{"rules": [{"name": ..., "pattern": ...}]}。"""
    with Path(path).open(encoding="utf-8") as handle:
        payload = json.load(handle)
    items = payload.get("rules") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"{path} 缺少 rules 列表")
    rules: list[ChapterRule] = []
    for item in items:
        try:
            rules.append(
                ChapterRule(
                    name=str(item["name"]),
                    pattern=str(item["pattern"]),
                    number_group=str(item.get("number_group") or "num"),
                )
            )
        except KeyError as exc:
            raise ValueError(f"规则缺少字段：{exc.args[0]}") from exc
    return rules


@dataclass(frozen=True)
class ChapterSlice:
    chapter_no: int
    title: str
    content: str
    declared_no: int | None = None
    rule: str = ""


@dataclass
class SplitResult:
    chapters: list[ChapterSlice] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.chapters)

    @property
    def empty_chapters(self) -> list[int]:
        return [chapter.chapter_no for chapter in self.chapters if not chapter.content]

    def numbers(self) -> list[int]:
        return [chapter.chapter_no for chapter in self.chapters]

    def validate(self) -> list[str]:
        """检查切分完整性：序号连续、内容非空、声明序号一致。"""
        issues: list[str] = []
        expected = list(range(1, len(self.chapters) + 1))
        if self.numbers() != expected:
            issues.append(f"章节序号不连续：{self.numbers()}")
        for chapter in self.chapters:
            if not chapter.content:
                issues.append(f"第 {chapter.chapter_no} 章正文为空")
            if chapter.declared_no is not None and chapter.declared_no != chapter.chapter_no:
                issues.append(f"第 {chapter.chapter_no} 章声明序号为 {chapter.declared_no}")
        return issues


class ChapterSplitter:
    """把整部小说文本切分为有序章节。

    标题规则可在构造时追加，也可通过 ``config_path`` 从 JSON 扩展；
    无法识别的文本按单章处理，重复或乱序的声明序号会告警并按实际顺序重新编号。
    """

    def __init__(
        self,
        rules: Iterable[ChapterRule] | None = None,
        *,
        config_path: str | Path | None = None,
        max_title_length: int = MAX_TITLE_LENGTH,
        logger: logging.Logger | None = None,
    ) -> None:
        merged = list(DEFAULT_RULES)
        if rules:
            merged.extend(rules)
        if config_path:
            merged.extend(load_rules(config_path))
        self._rules = merged
        self._max_title_length = max_title_length
        self._logger = logger or logging.getLogger(__name__)

    @property
    def rules(self) -> tuple[ChapterRule, ...]:
        return tuple(self._rules)

    def split(self, text: str) -> SplitResult:
        result = SplitResult()
        if not text or not text.strip():
            result.warnings.append("文本为空，无法切分")
            return result

        lines = text.splitlines()
        headings = self._find_headings(lines)
        if not headings:
            message = "未识别到任何章节标题，已将全文作为单一章节处理"
            result.warnings.append(message)
            self._logger.warning(message)
            result.chapters.append(
                ChapterSlice(chapter_no=1, title="全文", content=normalize_text(text))
            )
            return result

        preamble = normalize_text("\n".join(lines[: headings[0][0]]))
        if preamble:
            message = f"首个章节标题前有 {len(preamble)} 字前言，已忽略"
            result.warnings.append(message)
            self._logger.warning(message)

        for position, (line_index, line) in enumerate(headings, start=1):
            end = headings[position][0] if position < len(headings) else len(lines)
            content = normalize_text("\n".join(lines[line_index + 1 : end]))
            rule = self._matched_rule(line)
            declared = rule.parse(line) if rule is not None else None
            chapter = ChapterSlice(
                chapter_no=position,
                title=line,
                content=content,
                declared_no=declared,
                rule=rule.name if rule is not None else "",
            )
            if declared is not None and declared != position:
                message = f"第 {position} 个标题声明为第 {declared} 章/回，已按实际顺序重新编号"
                result.warnings.append(message)
                self._logger.warning(message)
            if not content:
                message = f"第 {position} 章《{line}》正文为空，已标记待核查"
                result.warnings.append(message)
                self._logger.warning(message)
            result.chapters.append(chapter)
        return result

    def validate(self, result: SplitResult) -> list[str]:
        return result.validate()

    def _find_headings(self, lines: list[str]) -> list[tuple[int, str]]:
        headings: list[tuple[int, str]] = []
        for index, raw in enumerate(lines):
            line = raw.strip()
            if not line or len(line) > self._max_title_length:
                continue
            if self._matched_rule(line) is not None:
                headings.append((index, line))
        return headings

    def _matched_rule(self, line: str) -> ChapterRule | None:
        for rule in self._rules:
            if rule.compiled.match(line):
                return rule
        return None


def split_chapters(text: str, splitter: ChapterSplitter | None = None) -> SplitResult:
    return (splitter or ChapterSplitter()).split(text)
