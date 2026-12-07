from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_LEXICON_PATH = Path(__file__).resolve().parent / "resources" / "sentiment_lexicon.txt"
NEGATIONS = ("不", "没", "没有", "无", "未", "别", "莫", "勿", "非", "弗", "毋", "罔", "岂")


def load_lexicon(path: str | Path = DEFAULT_LEXICON_PATH) -> dict[str, float]:
    lexicon: dict[str, float] = {}
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(None, 1)
        if len(parts) != 2:
            continue
        word, weight = parts
        try:
            lexicon[word] = float(weight)
        except ValueError:
            continue
    return lexicon


@dataclass(frozen=True)
class SentimentResult:
    chapter_no: int | None
    score: float
    status: str
    matched_terms: int
    raw_score: float


class SentimentAnalyzer:
    def __init__(
        self,
        lexicon: Mapping[str, float] | None = None,
        negation_window: int = 3,
        scale: float = 6.0,
        extreme_threshold: float = 0.95,
    ) -> None:
        self._lexicon = dict(lexicon) if lexicon is not None else load_lexicon()
        self._words = sorted(self._lexicon, key=len, reverse=True)
        self._negation_window = negation_window
        self._scale = scale
        self._extreme_threshold = extreme_threshold

    def _has_negation(self, text: str, index: int) -> bool:
        prefix = text[max(0, index - self._negation_window) : index]
        return any(negation in prefix for negation in NEGATIONS)

    def analyze(self, text: str, chapter_no: int | None = None) -> SentimentResult:
        if not text or not text.strip():
            return SentimentResult(chapter_no, 0.0, "empty", 0, 0.0)

        raw_score = 0.0
        matched_terms = 0
        for word in self._words:
            weight = self._lexicon[word]
            start = 0
            while True:
                index = text.find(word, start)
                if index == -1:
                    break
                if self._has_negation(text, index):
                    weight_here = -weight * 0.8
                else:
                    weight_here = weight
                raw_score += weight_here
                matched_terms += 1
                start = index + len(word)

        score = math.tanh(raw_score / self._scale) if self._scale > 0 else 0.0
        score = max(-1.0, min(1.0, score))
        if abs(score) >= self._extreme_threshold:
            status = "extreme"
        elif abs(score) < 1e-9:
            status = "zero"
        else:
            status = "ok"
        return SentimentResult(chapter_no, score, status, matched_terms, raw_score)

    def analyze_book(self, chapters: Iterable[tuple[int, str]]) -> list[SentimentResult]:
        return [self.analyze(text, chapter_no) for chapter_no, text in chapters]
