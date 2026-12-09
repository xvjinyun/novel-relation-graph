from __future__ import annotations

import json

import pytest

from app.crawler.adapters import (
    ADAPTER_FACTORIES,
    ConfigSiteAdapter,
    SiteAdapter,
    SiteConfig,
    create_adapter,
    find_site_config,
    load_site_configs,
    register_adapter,
)
from app.crawler.extract import ExtractedContent
from app.crawler.fetch import Fetcher
from fakes import example_site_config, make_fetcher, site_config_dict, site_transport


def test_list_works_resolves_relative_urls_and_skips_items_without_link():
    adapter = create_adapter(example_site_config())
    works = adapter.list_works(make_fetcher(site_transport()))

    assert [work.title for work in works] == ["红楼梦", "西游记"]
    assert works[0].url == "https://example.org/book/1"
    assert works[0].author == "曹雪芹"


def test_list_chapters_numbers_sequentially_from_one():
    adapter = create_adapter(example_site_config())
    work = adapter.list_works(make_fetcher(site_transport()))[0]

    chapters = adapter.list_chapters(make_fetcher(site_transport()), work)

    assert [chapter.chapter_no for chapter in chapters] == [1, 2, 3]
    assert chapters[0].title == "第一回 甄士隐梦幻识通灵"
    assert chapters[2].url == "https://example.org/book/1/chapter/3.html"


def test_fetch_chapter_returns_clean_content():
    adapter = create_adapter(example_site_config())
    work = adapter.list_works(make_fetcher(site_transport()))[0]
    chapter = adapter.list_chapters(make_fetcher(site_transport()), work)[0]

    content = adapter.fetch_chapter(make_fetcher(site_transport()), chapter)

    assert content.ok is True
    assert content.title == "第一回 甄士隐梦幻识通灵"
    assert "此开卷第一回也" in content.text
    assert "广告位招租" not in content.text


def test_new_site_only_needs_config_and_adapter_registration():
    class DemoAdapter(SiteAdapter):
        name = "demo"

        def __init__(self, config: SiteConfig) -> None:
            self.config = config

        def list_works(self, fetcher: Fetcher) -> list:
            return []

        def fetch_chapter(self, fetcher: Fetcher, ref) -> ExtractedContent:
            return ExtractedContent(ok=False, reason="not_used")

    register_adapter("demo")(DemoAdapter)
    try:
        adapter = create_adapter(example_site_config(adapter="demo"))
        assert isinstance(adapter, DemoAdapter)
        assert isinstance(adapter.config, SiteConfig)
    finally:
        ADAPTER_FACTORIES.pop("demo", None)


def test_default_adapter_is_config_driven():
    assert isinstance(create_adapter(example_site_config()), ConfigSiteAdapter)


def test_load_site_configs_from_json(tmp_path):
    path = tmp_path / "sites.json"
    data = {"sites": [site_config_dict(name="a", base_url="https://a.test", catalog_url="/list")]}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    configs = load_site_configs(path)

    assert [config.name for config in configs] == ["a"]
    assert configs[0].resolve("/book/1") == "https://a.test/book/1"


def test_missing_required_field_reports_field_name(tmp_path):
    path = tmp_path / "sites.json"
    path.write_text(json.dumps({"sites": [{"name": "broken"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="base_url"):
        load_site_configs(path)


def test_find_site_config_lists_available_names():
    configs = [example_site_config(), example_site_config(name="second")]
    with pytest.raises(KeyError, match="second"):
        find_site_config(configs, "missing")


def test_absolute_url_is_not_rebased():
    config = example_site_config()
    assert config.resolve("https://other.test/x") == "https://other.test/x"
