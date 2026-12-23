"""Слой доступа: маршруты, флаги и распознавание заглушек."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from lohvizor import config
from lohvizor.sources import access


class Net:
    """Подставной загрузчик: отвечает по адресу, помнит порядок вызовов."""

    cfg = SimpleNamespace(access_on=lambda way: True, reader_host="https://r.jina.ai/")

    def __init__(self, answers: dict[str, str]) -> None:
        self.answers, self.calls = answers, []

    def get(self, url, **kw):
        self.calls.append(url)
        for key, text in self.answers.items():
            if key in url:
                return SimpleNamespace(text=text, status_code=200)
        raise RuntimeError("curl: (7) Failed to connect")


def test_mirror_url_keeps_path_and_drops_old_lang():
    url = access.mirror_url("https://www.avito.ru/web/1/js/items?query=x&_x_tr_sl=ru", "de")
    assert url.startswith("https://www-avito-ru.translate.goog/web/1/js/items?")
    assert "query=x" in url and "_x_tr_tl=de" in url
    assert url.count("_x_tr_sl=") == 1  # старый язык не дублируется


def test_reader_url_uses_configured_host():
    assert access.reader_url("https://r.jina.ai/", "https://x.test/a") == "https://r.jina.ai/https://x.test/a"


@pytest.mark.parametrize(("text", "ok"), [
    ("<title>ShieldSquare Captcha</title>", False),
    ("blocked 403", False),
    ("Доступ ограничен: проблема с IP", False),
    ("отключите VPN", False),
    ("x" * 5000, True),
])
def test_gate(text, ok):
    assert bool(access.gate(text)) is not ok


def test_direct_answer_stops_the_chain():
    net = Net({"x.test": "y" * 5000})
    text, way = access.ask(net, "https://x.test/a")
    assert (way, len(net.calls)) == ("direct", 1)
    assert text == "y" * 5000


def test_short_direct_answer_is_fine():
    """JSON API отвечает коротко и это нормально: длину проверяем только у чужих маршрутов."""
    net = Net({"x.test": '{"items":[]}'})
    _text, way = access.ask(net, "https://x.test/a")
    assert way == "direct"


def test_gate_falls_through_to_reader():
    net = Net({"translate.goog": "<title>Captcha</title>", "r.jina.ai": "z" * 5000})
    _text, way = access.ask(net, "https://x.test/a")
    assert way == "reader"
    assert any("translate.goog" in c for c in net.calls)


def test_first_reader_starts_with_reader():
    net = Net({"r.jina.ai": "z" * 5000})
    _text, way = access.ask(net, "https://x.test/a", first="reader")
    assert way == "reader" and net.calls[0].startswith("https://r.jina.ai/")


def test_disabled_routes_are_skipped():
    net = Net({"r.jina.ai": "z" * 5000})
    net.cfg = SimpleNamespace(access_on=lambda way: way != "reader", reader_host="https://r.jina.ai/")
    with pytest.raises(RuntimeError):
        access.ask(net, "https://x.test/a")
    assert not any("jina" in c for c in net.calls)


def test_access_is_on_by_default(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("db: data/x.sqlite3\n", encoding="utf-8")
    cfg = config.load(path)
    assert all(cfg.access_on(way) for way in ("direct", "mirror", "reader"))
    assert cfg.reader_host == "https://r.jina.ai/"


def test_access_flags_can_be_turned_off(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("access:\n  reader: false\n  reader_host: https://read.example/\n", encoding="utf-8")
    cfg = config.load(path)
    assert cfg.access_on("direct") and cfg.access_on("mirror") and not cfg.access_on("reader")
    assert cfg.reader_host == "https://read.example/"
