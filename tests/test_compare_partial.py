"""Оборвавшаяся на середине площадка отдаёт собранное и помечается как недосмотренная."""
from __future__ import annotations

import threading

from lohvizor import compare, sources
from lohvizor.db import Db

from .test_platforms import lots
from .test_smoke import StubFx, make_cfg


def _run(tmp_path, monkeypatch, feed, keys, query="iphone 13 128"):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: feed[key]())
    return compare.run(cfg, Db(cfg.db), StubFx(), None, None, query, keys)


def test_broken_page_keeps_what_came_first(tmp_path, monkeypatch):
    """Первая страница оборвалась после двух лотов: они в выдаче, площадка не в «не ответили»."""
    def olx():
        yield from lots("olx", [10000, 11000])
        raise RuntimeError("olx: GET https://www.olx.uz failed: curl: (7)")

    res = _run(tmp_path, monkeypatch, {"olx": olx, "avito": lambda: iter(lots("avito", [30000, 31000]))},
                ["olx", "avito"], query="iphone 13 128")
    rows = {m["source"]: m for m in res["markets"]}
    assert rows["olx"]["count"] == 2
    assert rows["olx"]["partial"] is True
    assert rows["olx"]["error"] == ""
    assert rows["avito"]["partial"] is False


def test_silent_source_stays_silent(tmp_path, monkeypatch):
    """Ни одного лота до обрыва: площадка в «не ответили», partial не подменяет причину."""
    def olx():
        raise RuntimeError("olx: GET https://www.olx.uz failed: curl: (7)")
        yield  # pragma: no cover

    res = _run(tmp_path, monkeypatch, {"olx": olx, "avito": lambda: iter(lots("avito", [30000]))}, ["olx", "avito"])
    rows = {m["source"]: m for m in res["markets"]}
    assert (rows["olx"]["count"], rows["olx"]["partial"]) == (0, False)
    assert "curl" in rows["olx"]["error"]


def test_cut_without_any_lot_is_silence(tmp_path, monkeypatch):
    """Оборвалась, не отдав ни одного лота: это молчание с причиной, а не «досмотрела не всё»."""
    def dns():
        raise RuntimeError("dns: GET https://r.jina.ai/https://www.dns-shop.ru failed: curl: (7)")
        yield  # pragma: no cover

    res = _run(tmp_path, monkeypatch, {"dns": dns, "avito": lambda: iter(lots("avito", [30000]))}, ["dns", "avito"])
    rows = {m["source"]: m for m in res["markets"]}
    assert (rows["dns"]["count"], rows["dns"]["partial"]) == (0, False)
    assert "curl: (7)" in rows["dns"]["error"]


def test_slow_pages_are_not_silent(tmp_path, monkeypatch):
    """Сеть медленная, время на листание вышло: показываем собранное и говорим, что это не всё."""
    monkeypatch.setattr(compare, "DEEP_SECONDS", -1)
    many = lots("olx", [10000 + i for i in range(compare.LIMIT * 2)])
    for item in many[5:]:
        item.title = "Чехол для дивана"  # подходящих мало, листать надо дальше
    row = _run(tmp_path, monkeypatch, {"olx": lambda: iter(many)}, ["olx"])["markets"][0]
    assert (row["count"], row["partial"], row["error"]) == (5, True, "")


def test_deadline_keeps_what_came(tmp_path, monkeypatch):
    """Следующая страница зависла до самого дедлайна: первая не пропадает."""
    release = threading.Event()

    def slow(key):
        yield from lots(key, [10000, 11000, 12000])
        release.wait(10)

    cfg = make_cfg(tmp_path)
    cfg.http = {**(cfg.http or {}), "compare_deadline": 0.5}
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: slow(key))
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "iphone 13 128", ["olx", "avito"])
    release.set()
    assert [(m["count"], m["partial"], m["error"]) for m in res["markets"]] == [(3, True, "")] * 2
