"""Сборка анализа: местный рынок, сопоставление, экономика сделок."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import auto, flags, match, routes
from .db import Db, fresh_since
from .fx import Fx
from .normalize import condition_kind, norm_text
from .sources import parse_direction


def _images(row: sqlite3.Row | None) -> list[str]:
    if row is None or not row["images"]:
        return []
    try:
        return json.loads(row["images"])[:4]
    except Exception:
        return []


def listing_dict(row: sqlite3.Row) -> dict[str, Any]:
    keys = ("uid", "source", "ext_id", "title", "price", "currency", "price_rub", "url",
            "city", "region", "condition", "seller", "seller_id", "mark", "is_business", "description",
            "published_at", "first_seen", "last_seen")
    out = {k: row[k] for k in keys if k in row.keys()}  # noqa: SIM118 — sqlite3.Row отдаёт значения
    out["images"] = _images(row)
    out["flags"] = flags.public(out.get("title") or "", out.get("description") or "")
    out["cond"] = condition_kind(out.get("condition") or "", out.get("title") or "")
    return out


def median(values: list[float]) -> float | None:
    vals = sorted(v for v in values if v)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def _where(source: str, category: str | None, q: str | None,
           since: int = 0) -> tuple[str, list[Any]]:
    sql = " FROM listings WHERE source=? AND price_rub IS NOT NULL AND last_seen>=?"
    args: list[Any] = [source, since]
    if category:
        sql += " AND category=?"
        args.append(str(category))
    if q:
        sql += " AND (norm LIKE ? OR title LIKE ?)"
        args += [f"%{norm_text(q)}%", f"%{q}%"]
    return sql, args


def local_listings(db: Db, category: str | None, city_id: int | None, q: str | None,
                   limit: int = 60, source: str = "olx",
                   since: int = 0) -> list[sqlite3.Row]:
    where, args = _where(source, category, q, since)
    return db.conn.execute(f"SELECT *{where} ORDER BY price_rub ASC LIMIT ?",
                           [*args, limit]).fetchall()


def _bad(row: Any) -> bool:
    """Продавец сам написал, что вещь заблокирована, сломана или копия: дешёвой ценой это не находка."""
    return flags.bad(row["title"] or "", row["description"] or "")


def local_prices(db: Db, category: str | None, q: str | None, since: int = 0,
                 source: str = "olx") -> list[float]:
    """Все цены рынка: медиана по срезу самых дешёвых занижена."""
    where, args = _where(source, category, q, since)
    return [r["price_rub"] for r in db.conn.execute(f"SELECT price_rub{where}", args)
            if r["price_rub"]]


def market_snapshot(db: Db, category: str | None, q: str | None,
                    since: int = 0, source: str = "olx") -> dict[str, Any]:
    """Срез рынка без мусора: «куплю», доноры и аксессуары иначе дают крайние цены."""
    from .compare import junk

    where, args = _where(source, category, q, since)
    prices = sorted(p for r in db.conn.execute(f"SELECT title, price_rub{where}", args)
                    if (p := r["price_rub"]) and not junk(r["title"] or "", q or ""))
    # медиана устойчива и без среза, а крайние значения на длинном хвосте врёт — их подрезаем
    edges = (prices[len(prices) * 5 // 100:len(prices) * 95 // 100] or prices) if len(prices) >= 10 else prices
    med = median(prices)
    return {
        "count": len(prices),
        "median_rub": round(med) if med else None,
        "min_rub": round(edges[0]) if edges else None,
        "max_rub": round(edges[-1]) if edges else None,
    }


def build_analysis(cfg, db: Db, fx: Fx, direction: str, category: str | None,
                   q: str | None, min_margin: float, min_profit: float,
                   limit: int = 60) -> dict[str, Any]:
    """Список возможностей: дешевле местного рынка + перепродажа в другую страну."""
    buy_src, sell_src = parse_direction(direction)
    local = "olx" if "olx" in (buy_src, sell_src) else buy_src  # чей рынок считаем местным
    category = category if local == "olx" else None
    econ = dict(cfg.econ or {})
    econ["min_margin_pct"] = min_margin
    econ["min_profit_rub"] = min_profit
    window = tuple(cfg.match.get("price_window") or (0.45, 3.2))
    min_score = float(cfg.match.get("min_score") or 0.55)

    since = fresh_since(cfg.match.get("max_age_days"))
    # раздел OLX к Avito неприменим: у площадок разные id категорий
    buys = local_listings(db, category if buy_src == "olx" else None, None, q, 400, buy_src, since)
    local_median = median(local_prices(db, category, q, since, local))

    from .compare import junk  # compare сам берёт отсюда listing_dict

    out: list[dict[str, Any]] = []
    checked = 0  # посмотрели, но пары не нашлось
    for row in buys:
        buy_rub = row["price_rub"]
        if not buy_rub or junk(row["title"] or "", q or "") or _bad(row):
            continue  # «Куплю iPhone 13» или «донор» за копейки дали бы выдуманную выгоду
        cands = [r for r in db.candidates(sell_src, buy_rub, window, 600, since)
                 if r["price_rub"] and not junk(r["title"] or "", q or "")]
        # сначала сужаем до той же модели: 60 ближайших по цене часто вообще другие аппараты
        head = match.generation(row["title"])
        if head:
            cands = [r for r in cands if match.generation(r["title"]) == head]
        cands = [r for r in cands if not _bad(r)]
        # тот же отбор, что в прогоне: Pro/Max не выдаём за обычную модель
        scored = match.pick(row["title"], cands, min_score, 1)
        if scored:
            best, sc = scored[0]
            deal = routes.best(row["price"], row["currency"], best["price"], best["currency"],
                               buy_src, sell_src, fx, econ, cfg.routes, guess=auto.weigh(row["title"] or ""))
            sell = listing_dict(best)
        else:
            checked += 1
            continue  # такого же на второй площадке нет: цену продажи не выдумываем
        if deal is None:
            continue
        below_local = (1 - buy_rub / local_median) if local_median else 0.0
        # индекс выгодности: профит и скидка к местному рынку, нормированные на закупку
        score_idx = deal.margin + below_local * 0.6
        out.append({
            "buy": listing_dict(row),
            "sell": sell,
            "score": round(sc, 3),
            "synthetic": False,  # поле осталось для тех, кто читает API: выдуманных цен больше нет
            "deal": deal.as_dict(),
            "margin": deal.margin,
            "profit_rub": deal.profit_rub,
            "below_local": round(below_local, 4),
            "index": round(score_idx, 4),
            "direction": direction,
        })

    ok = [o for o in out if o["profit_rub"] >= min_profit and o["margin"] >= min_margin]
    ok.sort(key=lambda o: -o["index"])
    live = ok

    reviewed = [o for o in out if o["deal"]["buy_rub"] > 0]
    return {
        "direction": direction,
        "market": market_snapshot(db, category, q, since, local),
        "median_local": round(local_median) if local_median else None,
        "checked": len(reviewed) + checked,
        "passed": len(ok),
        "live": len(live),
        "items": ok[:limit],
        "best_margin": round(max((o["margin"] for o in live), default=0), 4),
        "total_profit": round(sum(o["profit_rub"] for o in live), 2),
    }


CHEAP_MIN = 3  # похожих, чтобы без запроса назвать обычную цену модели


def cheap_local(db: Db, fx: Fx, category: str | None, q: str | None,
                limit: int = 40, max_age_days: float | None = None) -> dict[str, Any]:
    """«Что здесь дешевле рынка» — без второй площадки."""
    since = fresh_since(max_age_days)
    rows = local_listings(db, category, None, q, 400, since=since)
    from . import goods
    from .compare import junk
    from .flip import STUB

    def kind(title: str) -> Any:
        """Без запроса у каждой модели своя обычная цена: айфон с приставкой не сравнить."""
        return "" if q else goods.key(title)

    # медиана по всему рынку без чехлов и «куплю»: они и тянули её вниз
    where, args = _where("olx", category, q, since)
    pools: dict[Any, list[float]] = {}
    for r in db.conn.execute(f"SELECT price_rub, title{where} ORDER BY price_rub ASC", args):
        if r["price_rub"] and not junk(r["title"] or "", q or ""):
            pools.setdefault(kind(r["title"] or ""), []).append(r["price_rub"])
    meds = {key: median(prices) for key, prices in pools.items() if q or len(prices) >= CHEAP_MIN}

    items = []
    for row in rows:
        med = meds.get(kind(row["title"] or ""))
        if not row["price_rub"] or not med or junk(row["title"] or "", q or "") or _bad(row):
            continue  # «Куплю» и чехлы всегда «дешевле рынка», но это не находка
        below = 1 - row["price_rub"] / med
        if below <= 0.05 or row["price_rub"] < med * STUB:  # 1 сум это не цена, а «договоримся»
            continue
        items.append({"buy": listing_dict(row), "below_local": round(below, 4),
                      "median_local": round(med), "index": round(below, 4)})
    items.sort(key=lambda i: i["below_local"], reverse=True)
    return {"market": market_snapshot(db, category, q, since), "items": items[:limit]}
