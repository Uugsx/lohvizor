from __future__ import annotations

import json
import time
from dataclasses import replace
from typing import Any

from . import auto, flags, match, routes, sources
from .compare import junk
from .config import Config, Search
from .db import Db, fresh_since
from .econ import Deal, passes
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import keyword_ok, norm_text
from .notifier import Notifier
from .relay import Relay
from .sources import olx

DEFAULT_TARGETS = {"olx": ["avito"], "avito": ["olx"]}


def avito_queries(db: Db, limit: int = 10) -> list[str]:
    """Модели, которые реально ищем на OLX: без них лента Avito отдаёт только новинки."""
    rows = db.conn.execute(
        "SELECT title FROM listings WHERE source='olx' ORDER BY last_seen DESC LIMIT 200"
    ).fetchall()
    seen: dict[str, list[Any]] = {}
    for r in rows:
        q = " ".join(match.model_query(r["title"]).split())
        head = match.generation(r["title"])
        if not q or not head:
            continue
        slot = seen.setdefault(head, [0, q])
        slot[0] += 1
    top = sorted(seen.values(), key=lambda v: -v[0])[:limit]
    return [q for _, q in top]


def with_query(search: Search, query: str | None) -> Search:
    if not query:
        return search
    sq = replace(search.avito, extra={**search.avito.extra, "query": query})
    return replace(search, avito=sq)


def store(db: Db, fx: Fx, listing: Listing, search: Search, stats: dict) -> bool:
    if not keyword_ok(listing.title, search.must_keywords, search.exclude_keywords):
        return False
    price_rub = fx.to_rub(listing.price, listing.currency)
    row = listing.to_row()
    new = db.upsert_listing(row, norm_text(listing.title), price_rub)
    if new:
        stats["stored"] += 1
    return new


RECHECK_AFTER = 3600  # сек: недавно виденное объявление не перепроверяем


def gone_checker(db: Db, fetcher: Fetcher):
    """Проверка «снято ли объявление» перед новой парой. Умеет только OLX (все страны)."""
    known: dict[str, bool] = {}

    def gone(row: Any) -> bool:
        if row["source"] not in olx.SITES or time.time() - row["last_seen"] < RECHECK_AFTER:
            return False
        uid = row["uid"]
        if uid not in known:
            known[uid] = olx.is_gone(fetcher, row["ext_id"], olx.SITES[row["source"]])
            if known[uid]:
                db.mark_gone(uid)
        return known[uid]
    return gone


def sell_targets(cfg: Config, source: str) -> list[str]:
    """Куда можно продать: площадки, до которых есть маршрут, плюс исходная пара OLX и Avito."""
    out = list(DEFAULT_TARGETS.get(source, []))
    return out + [k for k in sources.REGISTRY if k != source and k not in out
                  and any(r.get("to") != "*" for r in routes.matching(cfg.routes, source, k))]


def best_deal(cfg: Config, db: Db, fx: Fx, title: str, price: float | None, currency: str,
              source: str) -> tuple[Deal, Any] | None:
    """Лучшая живая пара на других площадках для одного объявления."""
    price_rub = fx.to_rub(price, currency)
    if not price_rub:
        return None
    window = tuple(cfg.match.get("price_window") or (0.45, 3.2))
    found = []
    for target in sell_targets(cfg, source):
        cands = [c for c in db.candidates(target, price_rub, window, 600, fresh_since(cfg.match.get("max_age_days")))
                 if not junk(c["title"] or "") and not flags.bad(c["title"] or "", c["description"] or "")]
        picked = match.pick(title, cands, float(cfg.match.get("min_score") or 0.55), 1)
        if picked:
            sell = picked[0][0]
            deal = routes.best(price, currency, sell["price"], sell["currency"], source, target, fx,
                               cfg.econ or {}, cfg.routes, guess=auto.weigh(title))
            if deal:
                found.append((deal, sell))
    return max(found, key=lambda x: x[0].profit_rub, default=None)


def run_search(cfg: Config, db: Db, fetcher: Fetcher, fx: Fx, notifier: Notifier,
               search: Search) -> dict[str, Any]:
    stats: dict[str, Any] = {"fetched": 0, "stored": 0, "pairs": 0, "notified": 0, "errors": []}
    relay = Relay(cfg)
    gone = gone_checker(db, fetcher)
    done: set[str] = set()  # при direction: both каждую площадку тянем один раз
    for direction in search.directions():
        buy_src, sell_src = sources.parse_direction(direction)
        for src in (buy_src, sell_src):
            if src in done:
                continue
            done.add(src)
            # сторона Avito тянем целевыми запросами по моделям со стороны OLX
            queries = (avito_queries(db) or [search.avito.as_params().get("query")]
                       if src == "avito" else [None])
            started = int(time.time())
            fetched = stored = 0
            errors: list[str] = []
            for q in queries:
                try:
                    for listing in sources.fetch(src, fetcher, with_query(search, q), relay,
                                                 cfg.avito_channel):
                        fetched += 1
                        stored += store(db, fx, listing, search, stats)
                except Exception as exc:
                    errors.append(f"{q or src}: {exc}")
            stats["fetched"] += fetched
            db.log_run(search.name, src, fetched, stored, started, "; ".join(errors)[:300] or None)
            if errors:
                stats["errors"].extend(f"{src}: {e}" for e in errors)
        stats["pairs"] += pair_direction(cfg, db, fx, notifier, search, direction, buy_src, sell_src, stats,
                                         gone)
    return stats


def pair_direction(cfg: Config, db: Db, fx: Fx, notifier: Notifier, search: Search,
                   direction: str, buy_src: str, sell_src: str, stats: dict, gone: Any = None) -> int:
    window = tuple(cfg.match.get("price_window") or (0.45, 3.2))
    min_score = float(cfg.match.get("min_score") or 0.55)
    max_pairs = int(cfg.match.get("max_pairs_per_listing") or 3)
    since = fresh_since(cfg.match.get("max_age_days"))
    econ = cfg.econ or {}
    made = 0
    for buy_row in db.conn.execute(
            "SELECT * FROM listings WHERE source=? AND last_seen>=?"
            " ORDER BY last_seen DESC LIMIT 300", (buy_src, since)).fetchall():
        if not keyword_ok(buy_row["title"], search.must_keywords, search.exclude_keywords) \
                or junk(buy_row["title"] or "", search.query) \
                or flags.bad(buy_row["title"] or "", buy_row["description"] or ""):
            continue  # «Куплю», муляж, чехол или «на запчасти» не покупка для перепродажи, заблокированный тоже
        cands = [
            {"uid": r["uid"], "title": r["title"], "price": r["price"],
             "currency": r["currency"], "price_rub": r["price_rub"]}
            for r in db.candidates(sell_src, buy_row["price_rub"], window, since=since)
            if not junk(r["title"] or "", search.query) and not flags.bad(r["title"] or "", r["description"] or "")
        ]
        for cand, sc in match.pick(buy_row["title"], cands, min_score, max_pairs):
            deal = routes.best(buy_row["price"], buy_row["currency"], cand["price"],
                               cand["currency"], buy_src, sell_src, fx, econ, cfg.routes,
                               guess=auto.weigh(buy_row["title"] or ""))
            if not passes(deal, econ):
                continue
            if gone and not db.has_pair(buy_row["uid"], cand["uid"]):
                if gone(buy_row):
                    break
                if gone(db.get_listing(cand["uid"])):
                    continue
            created = db.add_pair(buy_row["uid"], cand["uid"], direction, sc,
                                  deal.profit_rub, deal.margin)
            made += 1
            if not created:
                continue
            pair_row = db.conn.execute(
                "SELECT id, score FROM pairs WHERE buy_uid=? AND sell_uid=?",
                (buy_row["uid"], cand["uid"])).fetchone()
            if pair_row and notifier:
                buy = row_dict(buy_row)
                buy["images"] = _images(buy_row)
                sell = row_dict(db.get_listing(cand["uid"]))
                sell["images"] = _images(db.get_listing(cand["uid"]))
                if notifier.chat_id:
                    ok = notifier.send_pair(row_dict(pair_row), buy, sell, deal, search.name)
                    stats["notified"] += int(ok)
                if cfg.notify.get("console"):
                    notifier.console(notifier.deal_text(row_dict(pair_row), buy, sell, deal, search.name))
                if notifier.chat_id:
                    time.sleep(0.4)
    return made


def _images(row: Any) -> list[str]:
    if row is None or not row["images"]:
        return []
    try:
        return json.loads(row["images"])
    except Exception:
        return []


def row_dict(row: Any) -> dict[str, Any]:
    return {k: row[k] for k in row.keys()} if row is not None else {}  # noqa: SIM118
