"""Курсы помечаются: свежие, из кэша, старые после сбоя или запасные."""
from __future__ import annotations

from types import SimpleNamespace

from lotvizor import cli
from lotvizor.db import Db
from lotvizor.fx import Fx


def broken():
    raise RuntimeError("нет сети")


def test_origin_of_rates(tmp_path):
    db = Db(tmp_path / "x.db")
    fx = Fx(db, SimpleNamespace(), {"cache_ttl": 0})
    fx._live = broken
    fx.rates()
    assert fx.origin == "fallback"
    assert "запасные" in cli.fx_note(fx)
    fx._live = lambda: {"USD": 12900.0, "EUR": 14000.0, "RUB": 160.0}
    fx.rates(force=True)
    assert fx.origin == "live"
    fx._live = broken
    fx.rates(force=True)
    assert fx.origin == "stale"
    db.close()
