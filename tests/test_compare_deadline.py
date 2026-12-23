from __future__ import annotations

from lotvizor import compare, sources
from lotvizor.db import Db

from .test_platforms import lots
from .test_smoke import StubFx, make_cfg


def test_compare_does_not_wait_for_hung_source(tmp_path, monkeypatch):
    """Зависшая площадка не держит сравнение: остальные считаются, она помечена как не ответившая."""
    import threading
    import time as time_mod
    cfg = make_cfg(tmp_path)
    cfg.http = {**(cfg.http or {}), "compare_deadline": 0.5}
    release = threading.Event()
    feed = {"olx": lots("olx", [10000, 11000, 12000]), "avito": lots("avito", [30000, 31000, 32000])}

    def fetch(key, *a, **k):
        if key == "somon":
            release.wait(10)
            return iter([])
        return iter(feed[key])
    monkeypatch.setattr(sources, "fetch", fetch)
    notes = []
    started = time_mod.monotonic()
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "iphone 13 128", ["olx", "somon", "avito"],
                      note=notes.append)
    release.set()
    assert time_mod.monotonic() - started < 5
    rows = {m["source"]: m for m in res["markets"]}
    assert [m["source"] for m in res["markets"]] == ["olx", "somon", "avito"]  # порядок прежний
    assert (rows["olx"]["count"], rows["avito"]["count"]) == (3, 3)
    assert "не ответила" in rows["somon"]["error"]
    assert (res["links"][0]["buy"], res["links"][0]["sell"]) == ("olx", "avito")
