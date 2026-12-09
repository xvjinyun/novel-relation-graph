from __future__ import annotations

from app.crawler.dedupe import normalize_url, url_fingerprint


def test_equivalent_urls_share_one_fingerprint():
    noisy = "HTTPS://Example.ORG:443/book/1/?utm_source=weixin&utm_campaign=x#chapter"
    clean = "https://example.org/book/1"

    assert normalize_url(noisy) == clean
    assert url_fingerprint(noisy) == url_fingerprint(clean)


def test_query_parameter_order_is_ignored():
    assert url_fingerprint("https://a.test/x?b=2&a=1") == url_fingerprint("https://a.test/x?a=1&b=2")


def test_different_pages_have_different_fingerprints():
    first = url_fingerprint("https://a.test/book/1")
    second = url_fingerprint("https://a.test/book/2")
    assert first != second
    assert len(first) == 64


def test_tracking_parameters_are_removed():
    assert normalize_url("https://a.test/x?gclid=abc&id=7") == "https://a.test/x?id=7"


def test_root_path_keeps_slash_and_duplicate_slashes_are_collapsed():
    assert normalize_url("https://a.test") == "https://a.test/"
    assert normalize_url("https://a.test//book//1//") == "https://a.test/book/1"


def test_non_http_url_is_returned_as_is():
    assert normalize_url("  /book/1  ") == "/book/1"
    assert normalize_url("") == ""


def test_non_default_port_is_preserved():
    assert normalize_url("http://a.test:8080/book/1") == "http://a.test:8080/book/1"
