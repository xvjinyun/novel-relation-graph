from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from app.nlp.constants import STOPWORDS, SURNAMES
from app.nlp.tokenizer import Token, Tokenizer

_NAME_PATTERN = re.compile(r"^[\u4e00-\u9fff]{2,4}$")
_LOW_CONFIDENCE_FLAGS = frozenset({"n", "nz"})
_NON_NAME_SUFFIXES = frozenset("府园宫寺观楼阁堂庄村城县镇店院馆")


class PosTagger(Protocol):
    def pos_tag(self, text: str) -> list[Token]: ...


@dataclass(frozen=True)
class CharacterMention:
    name: str
    chapter_no: int | None
    confidence: float


@dataclass(frozen=True)
class CharacterFrequency:
    name: str
    chapter_no: int | None
    count: int


@dataclass
class ExtractionResult:
    mentions: list[CharacterMention]
    low_confidence: list[CharacterMention]
    chapter_counts: dict[str, int]

    @property
    def names(self) -> list[str]:
        return [mention.name for mention in self.mentions]


@dataclass
class BookCounts:
    per_chapter: dict[int, dict[str, int]]
    totals: dict[str, int]

    def details(self) -> list[CharacterFrequency]:
        rows: list[CharacterFrequency] = []
        for chapter_no, counts in sorted(self.per_chapter.items()):
            for name, count in sorted(counts.items()):
                rows.append(CharacterFrequency(name, chapter_no, count))
        return rows


class CharacterExtractor:
    def __init__(
        self,
        tokenizer: PosTagger | None = None,
        stopwords: Iterable[str] | None = None,
        surnames: Iterable[str] | None = None,
        low_confidence_threshold: float = 0.7,
    ) -> None:
        self._tokenizer = tokenizer or Tokenizer()
        self._stopwords = frozenset(stopwords) if stopwords is not None else STOPWORDS
        self._surnames = frozenset(surnames) if surnames is not None else SURNAMES
        self._low_confidence_threshold = low_confidence_threshold

    def _score(self, token: Token) -> float | None:
        word = token.word.strip()
        if len(word) < 2 or word in self._stopwords:
            return None
        if not _NAME_PATTERN.match(word):
            return None
        if word[-1] in _NON_NAME_SUFFIXES:
            return None
        if token.flag.startswith("nr"):
            return 1.0 if len(word) >= 3 else 0.8
        if token.flag in _LOW_CONFIDENCE_FLAGS and word[0] in self._surnames:
            return 0.5
        return None

    def extract(self, text: str, chapter_no: int | None = None) -> ExtractionResult:
        mentions: list[CharacterMention] = []
        low_confidence: list[CharacterMention] = []
        if text and text.strip():
            for token in self._tokenizer.pos_tag(text):
                confidence = self._score(token)
                if confidence is None:
                    continue
                mention = CharacterMention(token.word.strip(), chapter_no, confidence)
                mentions.append(mention)
                if confidence < self._low_confidence_threshold:
                    low_confidence.append(mention)
        counts = Counter(mention.name for mention in mentions)
        return ExtractionResult(mentions, low_confidence, dict(counts))

    def count_chapter(self, text: str, chapter_no: int | None = None) -> dict[str, int]:
        return self.extract(text, chapter_no).chapter_counts

    def count_book(self, chapters: Iterable[tuple[int, str]]) -> BookCounts:
        per_chapter: dict[int, dict[str, int]] = {}
        totals: Counter[str] = Counter()
        for chapter_no, text in chapters:
            counts = self.count_chapter(text, chapter_no)
            per_chapter[chapter_no] = counts
            totals.update(counts)
        return BookCounts(per_chapter, dict(totals))
