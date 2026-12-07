from __future__ import annotations

from app.nlp.sentiment import SentimentAnalyzer, load_lexicon


def test_positive_text_scores_positive():
    result = SentimentAnalyzer().analyze("他心中大喜，满面笑容，十分欢喜。", 1)
    assert result.score > 0
    assert result.matched_terms > 0


def test_negative_text_scores_negative():
    result = SentimentAnalyzer().analyze("他悲痛欲绝，泪流满面，心中愁苦。", 2)
    assert result.score < 0


def test_neutral_text_stays_within_small_range():
    result = SentimentAnalyzer().analyze("他走进房间，坐下喝茶，看了看窗外的树。", 3)
    assert -0.2 <= result.score <= 0.2


def test_score_never_exceeds_bounds():
    analyzer = SentimentAnalyzer(lexicon={"悲痛欲绝": 3.0, "欢喜": 2.0})
    positive = analyzer.analyze("欢喜" * 50)
    negative = analyzer.analyze("悲痛欲绝" * 50)
    assert -1.0 <= positive.score <= 1.0
    assert -1.0 <= negative.score <= 1.0
    assert positive.status == "extreme"
    assert negative.status == "extreme"


def test_empty_chapter_is_marked_for_review():
    result = SentimentAnalyzer().analyze("   ", 4)
    assert result.status == "empty"
    assert result.score == 0.0
    assert result.matched_terms == 0


def test_negation_flips_polarity():
    analyzer = SentimentAnalyzer(lexicon={"欢喜": 2.0})
    positive = analyzer.analyze("心中欢喜。")
    negative = analyzer.analyze("心中并不欢喜。")
    assert positive.score > 0
    assert negative.score < 0


def test_zero_score_chapter_is_flagged():
    result = SentimentAnalyzer(lexicon={"欢喜": 2.0}).analyze("今天天气很好。")
    assert result.score == 0.0
    assert result.status == "zero"


def test_analyze_book_returns_one_result_per_chapter():
    results = SentimentAnalyzer().analyze_book([(1, "欢喜。"), (2, "悲痛。")])
    assert [result.chapter_no for result in results] == [1, 2]
    assert results[0].score > results[1].score


def test_default_lexicon_is_loaded():
    lexicon = load_lexicon()
    assert lexicon["欢喜"] > 0
    assert lexicon["悲痛"] < 0
