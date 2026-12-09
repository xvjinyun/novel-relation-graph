from __future__ import annotations

import json
import logging

import pytest

from app.crawler.extract import ContentExtractor, SelectorConfig, normalize_text

BOOK_HTML = """
<html><head><title>第一回 甄士隐梦幻识通灵 - 某公版书站</title>
<style>.x { color: red }</style>
<script>var track = 1;</script>
</head>
<body>
  <nav><a href="/">首页</a><a href="/list">目录</a></nav>
  <div class="ad">限时优惠，点击购买</div>
  <article>
    <h1>第一回 甄士隐梦幻识通灵</h1>
    <p>此开卷第一回也。作者自云：因曾历过一番梦幻之后，故将真事隐去。</p>
    <p>　　《石头记》缘起既明，正当按那石上书云。</p>
  </article>
  <aside>相关推荐</aside>
  <footer>版权所有</footer>
</body></html>
"""


def test_noise_and_navigation_are_removed():
    result = ContentExtractor().extract(BOOK_HTML, url="http://example.com/1")

    assert result.ok is True
    assert result.title == "第一回 甄士隐梦幻识通灵"
    assert "此开卷第一回也" in result.text
    for noise in ("首页", "目录", "限时优惠", "相关推荐", "版权所有", "var track"):
        assert noise not in result.text


def test_empty_html_is_reported_and_logged(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.WARNING):
        result = ContentExtractor().extract("", url="http://example.com/empty")

    assert result.ok is False
    assert result.reason == "empty_html"
    assert result.text == ""
    assert "http://example.com/empty" in caplog.text


def test_short_content_is_rejected_with_url_in_log(caplog: pytest.LogCaptureFixture):
    html = "<article><h1>短章</h1><p>太短了。</p></article>"

    with caplog.at_level(logging.WARNING):
        result = ContentExtractor(min_content_chars=50).extract(html, url="http://example.com/s")

    assert result.ok is False
    assert result.reason == "content_too_short"
    assert result.length < 50
    assert "http://example.com/s" in caplog.text


def test_malformed_html_does_not_raise():
    html = "<div><h1>第三章 未闭合标题</h1><p>" + "正文内容很长，" * 20
    result = ContentExtractor().extract(html, url="http://example.com/broken")

    assert result.ok is True
    assert "正文内容很长" in result.text


def test_missing_title_falls_back_to_hint():
    html = "<div>" + "没有标题但有正文。" * 10 + "</div>"
    extractor = ContentExtractor()

    assert extractor.extract(html).reason == "missing_title"
    result = extractor.extract(html, title_hint="第七章 标题来源链接")
    assert result.ok is True
    assert result.title == "第七章 标题来源链接"


def test_title_site_suffix_is_stripped():
    html = "<html><head><title>第五回 游幻境指迷十二钗 | 公版书站</title></head>"
    html += "<body><div>" + "正文。" * 30 + "</div></body></html>"
    result = ContentExtractor().extract(html)
    assert result.title == "第五回 游幻境指迷十二钗"


def test_whitespace_is_collapsed():
    text = normalize_text("  多   个\t空格 \n\n\n 以及空行  ")
    assert "\t" not in text
    assert "  " not in text
    assert "\n\n\n" not in text
    assert text == "多 个 空格\n以及空行"


def test_fullwidth_characters_are_normalized():
    assert normalize_text("ＡＢＣ１２３，全角　空格") == "ABC123,全角 空格"
    assert normalize_text("") == ""


def test_custom_selector_config_is_used():
    config = SelectorConfig.from_mapping(
        {
            "content_selectors": [".chapter-body"],
            "title_selectors": [".chapter-name"],
            "min_content_chars": 10,
        }
    )
    extractor = ContentExtractor(config)
    html = (
        "<article>不该被选中</article>"
        '<div class="chapter-name">第九回 恋风流情友入家塾</div>'
        '<div class="chapter-body">' + "这一回正文。" * 10 + "</div>"
    )
    result = extractor.extract(html)

    assert result.ok is True
    assert result.title == "第九回 恋风流情友入家塾"
    assert "不该被选中" not in result.text


def test_config_loads_from_json_file(tmp_path):
    path = tmp_path / "selectors.json"
    path.write_text(
        json.dumps(
            {
                "content_selectors": [".body"],
                "title_selectors": [".name"],
                "noise_tags": ["nav"],
                "noise_selectors": [".ad"],
                "min_content_chars": 5,
            }
        ),
        encoding="utf-8",
    )
    config = SelectorConfig.load(path)
    assert config.min_content_chars == 5
    assert config.content_selectors == (".body",)
    assert "script" not in config.noise_tags


def test_default_config_matches_resources_file():
    config = SelectorConfig.load()
    assert "article" in config.content_selectors
    assert "script" in config.noise_tags
    assert config.min_content_chars == 50


def test_negative_min_chars_rejected():
    with pytest.raises(ValueError, match="min_content_chars"):
        ContentExtractor(min_content_chars=-1)
