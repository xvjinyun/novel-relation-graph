from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from app.nlp.alias import AliasNormalizer
from app.nlp.character_extractor import CharacterExtractor, ExtractionResult
from app.nlp.tokenizer import split_paragraphs

WindowSpec = int | str


class MentionExtractor(Protocol):
    def extract(self, text: str, chapter_no: int | None = None) -> ExtractionResult: ...


@dataclass(frozen=True)
class RelationEdge:
    char_a: str
    char_b: str
    weight: int
    normalized_weight: float


class CooccurrenceExtractor:
    def __init__(
        self,
        character_extractor: MentionExtractor | None = None,
        normalizer: AliasNormalizer | None = None,
        window: WindowSpec = 1,
    ) -> None:
        self._extractor = character_extractor or CharacterExtractor()
        self._normalizer = normalizer or AliasNormalizer()
        self._window = self._validate_window(window)

    @staticmethod
    def _validate_window(window: WindowSpec) -> WindowSpec:
        if window == "chapter":
            return "chapter"
        if isinstance(window, int) and not isinstance(window, bool) and window >= 1:
            return window
        raise ValueError("window 必须是正整数或 'chapter'")

    def _windows(self, paragraphs: list[str]) -> list[list[str]]:
        if self._window == "chapter":
            return [paragraphs]
        size = int(self._window)
        if size >= len(paragraphs):
            return [paragraphs]
        return [paragraphs[index : index + size] for index in range(len(paragraphs) - size + 1)]

    def extract_chapter(self, text: str, chapter_no: int | None = None) -> list[RelationEdge]:
        paragraphs = split_paragraphs(text)
        if not paragraphs:
            return []
        pair_counts: Counter[tuple[str, str]] = Counter()
        for window in self._windows(paragraphs):
            names: list[str] = []
            for paragraph in window:
                result = self._extractor.extract(paragraph, chapter_no)
                for mention in result.mentions:
                    name = self._normalizer.normalize(mention.name)
                    if name not in names:
                        names.append(name)
            for left in range(len(names)):
                for right in range(left + 1, len(names)):
                    pair = tuple(sorted((names[left], names[right])))
                    if pair[0] == pair[1]:
                        continue
                    pair_counts[pair] += 1
        return self._to_edges(pair_counts)

    def extract_book(self, chapters: Iterable[tuple[int, str]]) -> list[RelationEdge]:
        totals: Counter[tuple[str, str]] = Counter()
        for chapter_no, text in chapters:
            for edge in self.extract_chapter(text, chapter_no):
                totals[(edge.char_a, edge.char_b)] += edge.weight
        return self._to_edges(totals)

    @staticmethod
    def _to_edges(counter: Counter[tuple[str, str]]) -> list[RelationEdge]:
        if not counter:
            return []
        max_weight = max(counter.values())
        edges = [
            RelationEdge(char_a, char_b, weight, weight / max_weight)
            for (char_a, char_b), weight in counter.items()
        ]
        edges.sort(key=lambda edge: (-edge.weight, edge.char_a, edge.char_b))
        return edges
