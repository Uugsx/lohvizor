"""Оборвавшаяся на середине площадка отдаёт собранное и помечается как недосмотренная."""
from __future__ import annotations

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
