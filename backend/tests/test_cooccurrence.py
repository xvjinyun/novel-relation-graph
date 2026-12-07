from __future__ import annotations

import pytest

from app.nlp.alias import AliasNormalizer
from app.nlp.character_extractor import CharacterMention, ExtractionResult
from app.nlp.cooccurrence import CooccurrenceExtractor


class StubExtractor:
    def __init__(self, mapping: dict[str, list[str]]) -> None:
        self.mapping = mapping

    def extract(self, text: str, chapter_no: int | None = None) -> ExtractionResult:
        names = self.mapping.get(text, [])
        mentions = [CharacterMention(name, chapter_no, 1.0) for name in names]
        counts: dict[str, int] = {}
        for name in names:
            counts[name] = counts.get(name, 0) + 1
        return ExtractionResult(mentions, [], counts)


def make_extractor(
    mapping: dict[str, list[str]],
    window: int | str = 1,
    normalizer: AliasNormalizer | None = None,
) -> CooccurrenceExtractor:
    return CooccurrenceExtractor(
        character_extractor=StubExtractor(mapping),
        normalizer=normalizer or AliasNormalizer(),
        window=window,
    )


def test_pair_cooccurring_three_times_has_weight_three():
    mapping = {
        "第一段": ["贾宝玉", "林黛玉"],
        "第二段": ["林黛玉", "贾宝玉"],
        "第三段": ["贾宝玉", "林黛玉"],
    }
    edges = make_extractor(mapping).extract_chapter("第一段\n第二段\n第三段")
    assert len(edges) == 1
    assert {edges[0].char_a, edges[0].char_b} == {"贾宝玉", "林黛玉"}
    assert edges[0].weight == 3
    assert edges[0].normalized_weight == 1.0


def test_aliases_of_same_person_produce_no_self_loop():
    normalizer = AliasNormalizer()
    normalizer.merge("林黛玉", ["颦儿"])
    edges = make_extractor({"段落": ["林黛玉", "颦儿"]}, normalizer=normalizer).extract_chapter(
        "段落"
    )
    assert edges == []


def test_chapter_without_names_returns_empty():
    assert make_extractor({}).extract_chapter("只有景物描写。") == []


def test_chapter_window_differs_from_paragraph_window():
    mapping = {"第一段": ["贾宝玉", "林黛玉"], "第二段": ["贾宝玉", "林黛玉"]}
    paragraph_edges = make_extractor(mapping, window=1).extract_chapter("第一段\n第二段")
    chapter_edges = make_extractor(mapping, window="chapter").extract_chapter("第一段\n第二段")
    assert paragraph_edges[0].weight == 2
    assert chapter_edges[0].weight == 1


def test_cross_paragraph_pair_only_counts_in_chapter_window():
    mapping = {"第一段": ["贾宝玉"], "第二段": ["林黛玉"]}
    assert make_extractor(mapping, window=1).extract_chapter("第一段\n第二段") == []
    chapter_edges = make_extractor(mapping, window="chapter").extract_chapter("第一段\n第二段")
    assert len(chapter_edges) == 1
    assert chapter_edges[0].weight == 1


def test_book_extraction_aggregates_and_normalizes():
    mapping = {"第一段": ["贾宝玉", "林黛玉"], "第二段": ["贾宝玉", "薛宝钗"]}
    edges = make_extractor(mapping).extract_book([(1, "第一段"), (2, "第二段")])
    weights = {frozenset((edge.char_a, edge.char_b)): edge.weight for edge in edges}
    assert weights[frozenset(("贾宝玉", "林黛玉"))] == 1
    assert weights[frozenset(("贾宝玉", "薛宝钗"))] == 1
    assert all(0 <= edge.normalized_weight <= 1 for edge in edges)


def test_single_person_window_produces_no_edges():
    assert make_extractor({"段落": ["贾宝玉"]}).extract_chapter("段落") == []


def test_invalid_window_raises():
    with pytest.raises(ValueError):
        CooccurrenceExtractor(window=0)
    with pytest.raises(ValueError):
        CooccurrenceExtractor(window="bad")
