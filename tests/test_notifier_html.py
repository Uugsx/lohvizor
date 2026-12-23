from __future__ import annotations

from html.parser import HTMLParser

from lotvizor.econ import Deal
from lotvizor.notifier import Notifier


class Strict(HTMLParser):
    """Как Telegram: голый «&» без сущности считается ошибкой разметки."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.bad = []

    def handle_data(self, data):
        if "&" in data:
            self.bad.append(data)


def test_deal_text_escapes_ampersand_in_links():
    lot = {"title": "iPhone & чехол", "url": "https://www.avito.ru/x_1?context=a&b=c", "source": "avito", "city": ""}
    text = Notifier("t", "1").deal_text({"score": 0.9}, lot, lot, Deal(1, 2, 0, 0, 0, 0, 1, 1), "s")
    p = Strict()
    p.feed(text)
    assert p.bad == []
    assert "context=a&amp;b=c" in text


def test_disable_preview_does_not_mute_photo(monkeypatch):
    """disable_preview выключает превью ссылок, а не звук: фото с парой приходит со звуком."""
    n = Notifier("t", "1", disable_preview=True)
    sent = []
    monkeypatch.setattr(n, "_post", lambda method, payload: sent.append((method, payload)) or {"ok": True})
    lot = {"title": "x", "url": "u", "source": "olx", "images": ["https://x/1.jpg"]}
    assert n.send_pair({"id": 1, "score": 0.9}, lot, lot, Deal(1, 2, 0, 0, 0, 0, 1, 1), "s")
    assert sent[0][0] == "sendPhoto"
    assert "disable_notification" not in sent[0][1]
