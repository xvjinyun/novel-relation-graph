from __future__ import annotations

from app.nlp.character_extractor import CharacterExtractor
from app.nlp.tokenizer import Token


class StubTagger:
    def __init__(self, mapping: dict[str, list[Token]]) -> None:
        self.mapping = mapping

    def pos_tag(self, text: str) -> list[Token]:
        return self.mapping.get(text, [])


def test_filters_single_char_and_stopwords():
    tagger = StubTagger(
        {
            "文本": [
                Token("贾宝玉", "nr"),
                Token("林", "nr"),
                Token("此人", "nr"),
                Token("众人", "nr"),
                Token("却说", "n"),
            ]
        }
    )
    result = CharacterExtractor(tokenizer=tagger).extract("文本", chapter_no=1)
    assert result.names == ["贾宝玉"]


def test_three_mentions_count_three():
    tagger = StubTagger({"文本": [Token("贾宝玉", "nr")] * 3})
    extractor = CharacterExtractor(tokenizer=tagger)
    assert extractor.count_chapter("文本", 1) == {"贾宝玉": 3}


def test_low_confidence_candidate_is_flagged():
    tagger = StubTagger({"文本": [Token("贾某", "n")]})
    result = CharacterExtractor(tokenizer=tagger).extract("文本")
    assert result.names == ["贾某"]
    assert [mention.name for mention in result.low_confidence] == ["贾某"]
    assert result.mentions[0].confidence == 0.5


def test_non_person_tokens_are_ignored():
    tagger = StubTagger({"文本": [Token("桌椅", "n"), Token("大观园", "nz")]})
    assert CharacterExtractor(tokenizer=tagger).extract("文本").names == []


def test_place_names_are_filtered():
    tagger = StubTagger(
        {"文本": [Token("荣国府", "nr"), Token("大观园", "nr"), Token("潇湘馆", "nr")]}
    )
    assert CharacterExtractor(tokenizer=tagger).extract("文本").names == []


def test_book_counts_sum_per_chapter():
    tagger = StubTagger(
        {
            "第一章": [Token("贾宝玉", "nr"), Token("林黛玉", "nr"), Token("贾宝玉", "nr")],
            "第二章": [Token("贾宝玉", "nr")],
        }
    )
    book = CharacterExtractor(tokenizer=tagger).count_book([(1, "第一章"), (2, "第二章")])
    assert book.per_chapter[1] == {"贾宝玉": 2, "林黛玉": 1}
    assert book.per_chapter[2] == {"贾宝玉": 1}
    assert book.totals == {"贾宝玉": 3, "林黛玉": 1}
    assert book.per_chapter[1]["贾宝玉"] + book.per_chapter[2]["贾宝玉"] == book.totals["贾宝玉"]


def test_book_details_are_sorted_by_chapter():
    tagger = StubTagger({"一": [Token("贾宝玉", "nr")], "二": [Token("林黛玉", "nr")]})
    book = CharacterExtractor(tokenizer=tagger).count_book([(2, "二"), (1, "一")])
    assert [(row.chapter_no, row.name, row.count) for row in book.details()] == [
        (1, "贾宝玉", 1),
        (2, "林黛玉", 1),
    ]


def test_empty_text_returns_empty_result():
    result = CharacterExtractor(tokenizer=StubTagger({})).extract("")
    assert result.mentions == []
    assert result.chapter_counts == {}


def test_real_tokenizer_recognizes_classical_names():
    result = CharacterExtractor().extract("贾宝玉见了林黛玉，二人相视而笑。", 1)
    assert "贾宝玉" in result.names
    assert "林黛玉" in result.names
