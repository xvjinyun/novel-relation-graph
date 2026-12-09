from __future__ import annotations

import json

import pytest

from app.parser.chapters import ChapterRule, ChapterSplitter, chinese_to_int, split_chapters


def build_classical(count: int) -> str:
    lines: list[str] = []
    for number in range(1, count + 1):
        lines.append(f"第{number}回 测试回目{number}")
        lines.append(f"这是第{number}回的正文内容，用于验证章节切分是否完整。" * 3)
        lines.append("")
    return "\n".join(lines)


def test_120_chapters_are_split_without_gaps():
    result = split_chapters(build_classical(120))

    assert result.ok is True
    assert len(result.chapters) == 120
    assert result.numbers() == list(range(1, 121))
    assert result.chapters[0].title == "第1回 测试回目1"
    assert "第120回的正文内容" in result.chapters[-1].content


def test_modern_chapter_headings_are_recognized():
    text = "\n".join(
        [
            "第一章 初入大观园",
            "黛玉初进贾府，处处留心。" * 4,
            "第二章 宝玉摔玉",
            "宝玉听说黛玉无玉，登时发作起来。" * 4,
        ]
    )
    result = split_chapters(text)

    assert [chapter.title for chapter in result.chapters] == ["第一章 初入大观园", "第二章 宝玉摔玉"]
    assert result.chapters[0].declared_no == 1
    assert result.warnings == []


def test_arabic_and_chinese_numbers_are_parsed():
    result = split_chapters("第12章 标题\n正文一\n第13回 标题二\n正文二")

    assert [chapter.chapter_no for chapter in result.chapters] == [1, 2]
    assert [chapter.declared_no for chapter in result.chapters] == [12, 13]
    assert len(result.warnings) == 2


def test_chinese_numeral_conversion():
    assert chinese_to_int("一") == 1
    assert chinese_to_int("十") == 10
    assert chinese_to_int("十二") == 12
    assert chinese_to_int("二十") == 20
    assert chinese_to_int("一百零五") == 105
    assert chinese_to_int("一百二十") == 120
    assert chinese_to_int("两") == 2
    assert chinese_to_int("abc") is None


def test_text_without_headings_is_a_single_chapter():
    result = split_chapters("这是一段没有任何章节标题的散文，应当整篇作为一个章节处理。" * 3)

    assert result.ok is True
    assert len(result.chapters) == 1
    assert result.chapters[0].chapter_no == 1
    assert "没有任何章节标题" in result.chapters[0].content
    assert any("单一章节" in warning for warning in result.warnings)


def test_duplicate_and_out_of_order_numbers_are_renumbered(tmp_path, caplog):
    text = "\n".join(
        [
            "第三回 先出现的内容",
            "正文甲" * 5,
            "第二回 后出现的内容",
            "正文乙" * 5,
            "第二回 重复的标题",
            "正文丙" * 5,
        ]
    )
    with caplog.at_level("WARNING"):
        result = split_chapters(text)

    assert result.numbers() == [1, 2, 3]
    assert [chapter.declared_no for chapter in result.chapters] == [3, 2, 2]
    assert len([w for w in result.warnings if "重新编号" in w]) == 2
    assert "重新编号" in caplog.text


def test_empty_chapter_is_marked_but_split_succeeds():
    text = "第一回 有内容\n正文内容。\n第二回 空章\n第三回 又有内容\n正文内容。"

    result = split_chapters(text)

    assert len(result.chapters) == 3
    assert result.empty_chapters == [2]
    assert any("正文为空" in warning for warning in result.warnings)
    assert len(result.validate()) >= 1


def test_preamble_before_first_heading_is_reported():
    result = split_chapters("书名：测试小说\n作者：某人\n第一回 起点\n正文。")

    assert len(result.chapters) == 1
    assert any("前言" in warning for warning in result.warnings)


def test_custom_rule_from_config_file(tmp_path):
    config = tmp_path / "rules.json"
    config.write_text(
        json.dumps({"rules": [{"name": "卷标题", "pattern": r"^第(?P<num>[一二三四五六七八九十]+)卷"}]}),
        encoding="utf-8",
    )
    splitter = ChapterSplitter(config_path=config)
    result = splitter.split("第一卷 风月宝鉴\n正文一。\n第二卷 石头记\n正文二。")

    assert len(result.chapters) == 2
    assert result.chapters[0].rule == "卷标题"
    assert result.chapters[0].declared_no == 1


def test_loaded_rules_require_fields(tmp_path):
    config = tmp_path / "rules.json"
    config.write_text(json.dumps({"rules": [{"pattern": "^第(?P<num>\\d+)节"}]}), encoding="utf-8")

    with pytest.raises(ValueError, match="name"):
        ChapterSplitter(config_path=config)


def test_extra_rule_can_be_passed_directly():
    splitter = ChapterSplitter(
        rules=[ChapterRule(name="节", pattern=r"^第(?P<num>\d+)节[ 　]*(?P<title>.*)$",
                           parser=int)]
    )
    result = splitter.split("第1节 起\n正文甲。\n第2节 承\n正文乙。")

    assert [chapter.title for chapter in result.chapters] == ["第1节 起", "第2节 承"]
    assert result.chapters[-1].rule == "节"


def test_long_lines_are_not_treated_as_titles():
    long_line = "第一回 " + "很长的正文行" * 20
    result = split_chapters(long_line + "\n正文。")

    assert len(result.chapters) == 1
    assert result.chapters[0].title == "全文"


def test_empty_text_returns_no_chapters():
    result = split_chapters("   ")
    assert result.ok is False
    assert result.chapters == []
    assert result.warnings
