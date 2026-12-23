"""Прокси в виде, как их дают продавцы: «host:port:user:pass» или без схемы."""
import pytest

from lohvizor.config import proxy_url


@pytest.mark.parametrize(("text", "url"), [
    ("http://u:p@1.2.3.4:8080", "http://u:p@1.2.3.4:8080"),
    ("socks5://1.2.3.4:1080", "socks5://1.2.3.4:1080"),
    ("1.2.3.4:8080", "http://1.2.3.4:8080"),
    (" 1.2.3.4:3128 ", "http://1.2.3.4:3128"),
    ("1.2.3.4:8080:user:pass", "http://user:pass@1.2.3.4:8080"),
    ("1.2.3.4:8080:user:p@ss", "http://user:p%40ss@1.2.3.4:8080"),
    ("user:pass@1.2.3.4:8080", "http://user:pass@1.2.3.4:8080"),
])
def test_proxy_url(text, url):
    assert proxy_url(text) == url


def test_config_gives_urls(tmp_path):
    from lohvizor.config import load

    cfg = tmp_path / "config.yaml"
    cfg.write_text("http:\n  proxies:\n    - 1.2.3.4:8080:user:pass\n    - ''\n", encoding="utf-8")
    assert load(cfg).proxies == ["http://user:pass@1.2.3.4:8080"]
