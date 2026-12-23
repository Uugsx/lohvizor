"""Раздел площадки целиком: свежие объявления и то, что в них выгодно перепродать на месте."""
from __future__ import annotations

import json
import sqlite3
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from . import cities, compare, flip, match, sources
from .analysis import fresh_since, listing_dict
from .config import Config
from .db import Db
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import norm_text, title_has

FRESH = 24  # сколько свежих объявлений показать под находками


def load(conn: sqlite3.Connection, key: str) -> dict[str, Any]:
    """Сохранённый список разделов площадки: {"at": время, "rows": [...]}."""
    row = conn.execute("SELECT value FROM meta WHERE key=?", (f"sections:{key}",)).fetchone()
    return json.loads(row["value"]) if row else {"at": 0, "rows": []}


def store(conn: sqlite3.Connection, key: str, rows: list[dict[str, Any]]) -> int:
    old, title = len(load(conn, key)["rows"]), sources.REGISTRY[key].title
    if not rows or len(rows) < old / 2:  # блок или урезанный ответ: прежний список лучше
        raise ValueError(f"{title} отдал разделов: {len(rows)} из {old}, оставил прежний список" if old
                         else f"{title} не отдал список разделов, попробуй позже")
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (f"sections:{key}", json.dumps({"at": int(time.time()), "rows": rows}, ensure_ascii=False)))
    return len(rows)


def tree(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes = [{"id": r["id"], "name": r["name"], "slug": r["slug"], "parent": r["parent"], "children": []} for r in rows]
    tops = {n["slug"]: n for n in nodes if not n["parent"]}
    for node in nodes:
        if node["parent"] in tops:
            tops[node["parent"]]["children"].append(node)
    return list(tops.values())


def known(db: Db, key: str, since: int) -> flip.Items:
    """Свежие объявления площадки, собранные раньше: по ним рыночная цена точнее."""
    return [(Listing(source=key, ext_id=r["ext_id"], title=r["title"], url=r["url"], city=r["city"] or "", seller=r["seller"] or "",
                     condition=r["condition"] or "", is_business=bool(r["is_business"])), r["price_rub"])
            for r in db.candidates(key, None, (0, 0), 5000, since) if r["price_rub"] and not compare.junk(r["title"] or "")]


def finds(items: flip.Items, market: flip.Items) -> list[tuple[Listing, dict[str, Any]]]:
    """Сравниваем только одинаковые модели: общая цена раздела «Телефоны» ни о чём не говорит."""
    groups: dict[Any, flip.Items] = defaultdict(list)
    for item, rub in market:
        model = match.generation(item.title)
        if model:
            groups[model, match.variant(item.title)].append((item, rub))
    fresh = {item.uid: item for item, _ in items}
    out = []
    for group in groups.values():
        pool = compare.drop_outliers(group)
        out += flip.find([(fresh[x.uid], rub) for x, rub in pool if x.uid in fresh], {}, pool)
    out.sort(key=lambda x: (x[1]["doubtful"], -x[1]["profit_rub"]))
    return out[:flip.SHOW]


def local(cfg: Config, db: Db, key: str, q: str = "") -> dict[str, Any]:
    """Перепродажа внутри площадки по уже собранным объявлениям."""
    pool = [x for x in known(db, key, fresh_since(cfg.match.get("max_age_days"))) if not q or title_has(x[0].title, q)]
    return {"source": key, "count": len(pool),
            "flips": [{"lot": listing_dict(db.get_listing(x.uid)), "deal": deal} for x, deal in finds(pool, pool)]}


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, key: str, category_id: int, city: str, limit: int,
        step: Callable[[int], None] = lambda n: None) -> dict[str, Any]:
    search = sources.simple_search(key, "", limit, city_id=cities.city_id(city, key), city=cities.latin(city))
    search.sources[key].category_id = category_id
    items: list[tuple[Listing, float]] = []
    total, error = 0, ""
    seen: set[str] = set()
    try:
        for item in sources.fetch(key, fetcher, search):
            total += 1
            step(total)
            rub = fx.to_rub(item.price, item.currency)
            if not rub or item.uid in seen or not cities.fits(city, item) or compare.junk(item.title):
                continue
            seen.add(item.uid)
            db.upsert_listing(item.to_row(), norm_text(item.title), rub)
            items.append((item, rub))
    except Exception as exc:
        if not items:
            raise
        error = str(exc)[:200]  # часть страниц есть: показываем её

    def lot(item: Listing) -> dict[str, Any]:
        return listing_dict(db.get_listing(item.uid))
    return {"source": key, "total": total, "count": len(items), "error": error,
            "models": sum(bool(match.generation(x.title)) for x, _ in items),
            "flips": [{"lot": lot(x), "deal": deal} for x, deal in finds(items, known(db, key, fresh_since(cfg.match.get("max_age_days"))))],
            "items": [lot(x) for x, _ in items[:FRESH]]}
