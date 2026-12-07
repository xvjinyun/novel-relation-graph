from __future__ import annotations

import time

from app.nlp.tokenizer import Token, Tokenizer, split_paragraphs


class CountingBackend:
    def __init__(self) -> None:
        self.calls = 0

    def cut(self, text: str) -> list[str]:
        self.calls += 1
        return ["测试"]

    def pos_tag(self, text: str) -> list[Token]:
        self.calls += 1
        return [Token("测试", "v")]


def test_cut_keeps_classical_names_intact():
    words = Tokenizer().cut("贾宝玉与林黛玉在大观园中相遇，二人相视而笑。")
    assert "贾宝玉" in words
    assert "林黛玉" in words


def test_pos_tag_marks_person_names_as_nr():
    tokens = {token.word: token.flag for token in Tokenizer().pos_tag("贾宝玉见了林黛玉。")}
    assert tokens["贾宝玉"].startswith("nr")
    assert tokens["林黛玉"].startswith("nr")


def test_empty_input_returns_empty_list():
    tokenizer = Tokenizer()
    assert tokenizer.cut("") == []
    assert tokenizer.pos_tag("") == []
    assert tokenizer.pos_tag("   ") == []


def test_cache_hit_returns_identical_result():
    backend = CountingBackend()
    tokenizer = Tokenizer(backend=backend)
    first = tokenizer.pos_tag("同一段文本")
    second = tokenizer.pos_tag("同一段文本")
    assert first == second
    assert backend.calls == 1
    assert tokenizer.cache_info()["hits"] == 1
    assert tokenizer.cache_info()["misses"] == 1


def test_cache_eviction_respects_size():
    backend = CountingBackend()
    tokenizer = Tokenizer(backend=backend, cache_size=1)
    tokenizer.pos_tag("第一段")
    tokenizer.pos_tag("第二段")
    assert tokenizer.cache_info()["size"] == 1
    assert tokenizer.cache_info()["misses"] == 2


def test_clear_cache_resets_stats():
    tokenizer = Tokenizer(backend=CountingBackend())
    tokenizer.pos_tag("文本")
    tokenizer.clear_cache()
    assert tokenizer.cache_info() == {"hits": 0, "misses": 0, "size": 0}


def test_batch_and_chapter_processing():
    tokenizer = Tokenizer()
    paragraphs = split_paragraphs("第一段。\n\n第二段。")
    assert paragraphs == ["第一段。", "第二段。"]
    assert len(tokenizer.cut_batch(paragraphs)) == 2
    assert len(tokenizer.process_chapter("第一段。\n\n第二段。")) == 2
    assert split_paragraphs("   ") == []


def test_chapter_of_5000_chars_within_5_seconds():
    tokenizer = Tokenizer()
    tokenizer.cut("预热")
    text = ("贾宝玉与林黛玉在大观园中赏花，薛宝钗在一旁微笑不语。" * 220)[:5000]
    assert len(text) == 5000
    start = time.perf_counter()
    tokens = tokenizer.pos_tag(text)
    elapsed = time.perf_counter() - start
    assert tokens
    assert elapsed < 5.0
