"""Живая проверка поиска по всем площадкам. В CI не идёт: ходит в настоящие сайты.

    .venv/bin/python -m tests.live "PlayStation 5" [olx_pl,mymarket]

База временная, программу на компьютере не трогает. Avito идёт напрямую, магазины с обходом
и eBay (нужен ключ) пропускаются. Отмечает площадки, где пусто при непустой выдаче
или цена сильно не похожа на остальные страны: их названия и надо читать глазами.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any

import yaml

from lohvizor import compare, config, sources
from lohvizor.db import Db
from lohvizor.fx import Fx
from lohvizor.http_client import Fetcher
from lohvizor.relay import Relay

SKIP = {"ozon", "wildberries", "dns", "mvideo", "ebay"}
CONFIG = {"db": "db.sqlite3", "http": {"timeout": 25, "retries": 2, "impersonate": "chrome", "compare_deadline": 80},
          "avito": {"channel": "direct", "relay": False}, "fx": {"cache_ttl": 21600, "fallback_rub_uzs": 145.0},
          "match": {"min_score": 0.55, "price_window": [0.45, 3.2], "max_age_days": 14}}


def main(query: str, keys: list[str]) -> None:
    home = Path(tempfile.mkdtemp())
    (home / "c.yaml").write_text(yaml.safe_dump(CONFIG), encoding="utf-8")
    cfg = config.load(home / "c.yaml")
    fetcher = Fetcher(cfg)
    Fx(Db(cfg.db), fetcher, cfg.fx).to_rub(1, "EUR")  # курсы один раз на всех
    real, seen = sources.fetch, dict.fromkeys(keys, 0)

    def counted(key: str, *a: Any, **k: Any) -> Any:
        for item in real(key, *a, **k):
            seen[key] += 1
            yield item

    def one(key: str) -> dict[str, Any]:
        (home / key).mkdir()
        shutil.copy(cfg.db, home / key / "db.sqlite3")
        own = config.load(shutil.copy(home / "c.yaml", home / key / "c.yaml"))
        db = Db(own.db)
        row: dict[str, Any] = compare.run(own, db, Fx(db, fetcher, own.fx), fetcher, Relay(own), query, [key])["markets"][0]
        return row

    sources.fetch = counted
    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(one, keys))
    shutil.rmtree(home, ignore_errors=True)
    common = median([r["median_rub"] for r in rows if r["count"] >= compare.MIN_SAMPLE] or [1])
    for r in rows:
        key, ratio = r["source"], (r.get("median_rub") or 0) / common
        mark = "ОШИБКА " + r["error"][-60:] if r["error"] else "НОЛЬ" if seen[key] and not r["count"] else \
            "ЦЕНА" if r["count"] and not 0.5 < ratio < 2 else ""
        print(f"{key:22}{r['count']:4} из {seen[key]:<4} x{ratio:.2f} {mark:8}", [i["title"][:45] for i in r["items"][:3]])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(",") if len(sys.argv) > 2 else [k for k in sources.REGISTRY if k not in SKIP])
