"""Разбор дерева разделов OLX и канал relay: без сети, на подставных ответах."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from lotvizor import catalog
from lotvizor import relay as relay_mod

HOME = """<a href="/elektronika/">Электроника</a><a href="/tashkent/">Ташкент</a>
<a href="/pomoshch/">Помощь</a><a href="/dom-i-sad/">Дом и сад</a><a href="/oz/">uz</a>"""
PAGES = {
    "elektronika/": '<h1>Электроника в Ташкенте</h1>{"category":{"id":37}}'
                    '<a href="/elektronika/telefony/">telefony</a><a href="/elektronika/tashkent/">Ташкент</a>'
                    '<a href="/elektronika/noutbuki/">Ноутбуки</a><a href="/dom-i-sad/mebel/">чужой</a>',
    "elektronika/telefony/": '<h1>Мобильные телефоны в Ташкенте</h1>{\\"category\\":{\\"id\\":85}}',
    "elektronika/noutbuki/": '<title>Купить ноутбуки — OLX</title>{"category":{"id":86}}',
    "dom-i-sad/": "<h1>Дом и сад</h1> без id раздела",
}


class FakeFetcher:
    def __init__(self):
        self.urls = []

    def get(self, url, headers=None):
        self.urls.append(url)
        path = url.removeprefix(catalog.HOME)
        if not path:
            return SimpleNamespace(text=HOME)
        if path not in PAGES:
            raise RuntimeError("HTTP 404")
        return SimpleNamespace(text=PAGES[path])


def test_crawl_builds_tree_and_skips_cities_and_service_pages():
    fetcher, steps = FakeFetcher(), []
    rows = catalog.crawl(fetcher, pause=0, on_step=steps.append)
    assert rows == [
        {"id": 37, "name": "Электроника", "slug": "elektronika", "parent": None},
        {"id": 85, "name": "Мобильные телефоны", "slug": "elektronika/telefony", "parent": "elektronika"},
        {"id": 86, "name": "Ноутбуки", "slug": "elektronika/noutbuki", "parent": "elektronika"},
    ]
    assert steps == ["Мобильные телефоны", "Ноутбуки"]
    fetched = " ".join(fetcher.urls)
    for skipped in ("tashkent", "pomoshch", "mebel"):  # города, служебные и чужие разделы не открываем
        assert skipped not in fetched


@pytest.mark.parametrize(("html", "name"), [
    ("<h1>Продажа квартир в Ташкенте</h1>", "Квартир"),
    ("<title>купить велосипеды | OLX</title>", "Велосипеды"),
    ("<p>нет заголовка</p>", ""),
])
def test_name_from_title(html, name):
    assert catalog._name_from_title(html) == name


def make_relay(monkeypatch, answers, **avito):
    naps = []
    monkeypatch.setattr(relay_mod.time, "sleep", naps.append)
    r = relay_mod.Relay(SimpleNamespace(avito={"relay_pause": 0, **avito}))
    seq = iter(answers)

    def get(*a, **k):
        ans = next(seq)
        if isinstance(ans, Exception):
            raise ans
        return ans
    fake = SimpleNamespace(get=get)
    r.sessions = []

    def session():
        r.sessions.append(r._local.__dict__.get("session"))
        return fake
    monkeypatch.setattr(r, "_session", session)
    return r, naps


def ok_json(data):
    return SimpleNamespace(status_code=200, text="{}", json=lambda: data)


def test_relay_recovers_after_network_error(monkeypatch):
    r, naps = make_relay(monkeypatch, [ConnectionError("dns"), ok_json({"items": [1]})])
    r._local.session = "старая"
    assert r.get_json({"q": "x"}) == {"items": [1]}
    assert r.sessions == ["старая", None]  # после сбоя сети соединение открывается заново
    assert naps == [2.0]
    assert r.stats == {"ok": 1, "fail": 0}


def test_relay_quarantine_after_repeated_failures(monkeypatch):
    bad = SimpleNamespace(status_code=429, text="")
    r, _ = make_relay(monkeypatch, [bad] * 20)
    for _ in range(relay_mod.FAIL_LIMIT):
        with pytest.raises(relay_mod.RelayError, match="429"):
            r.get_json({}, retries=1)
    assert not r.available()
    with pytest.raises(relay_mod.RelayError, match="карантин"):
        r.get_json({})
    r.note_ok()
    assert r.available()


def test_relay_off_and_not_json(monkeypatch):
    r, _ = make_relay(monkeypatch, [], relay=False)
    with pytest.raises(relay_mod.RelayError, match="выключен"):
        r.get_json({})
    page = SimpleNamespace(status_code=200, text="<html>капча</html>", json=lambda: (_ for _ in ()).throw(ValueError()))
    r, _ = make_relay(monkeypatch, [page])
    with pytest.raises(relay_mod.RelayError, match="не JSON"):
        r.get_json({}, retries=1)
