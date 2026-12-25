"""Спрос: какие модели уходят быстро, почём и на каких сейчас есть что заработать.

Продажу площадки не показывают. Судим по тому, за сколько дней объявления пропадают (`life`), это оценка.
Следить за пропажей умеем на OLX и Avito, на остальных площадках остаются цены и выгодные объявления.
"""
from __future__ import annotations

import itertools
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from . import compare, flip, goods, hidden, life, sections, sources
from .analysis import fresh_since, listing_dict, median
from .config import Config
from .db import Db
from .fx import Fx
from .http_client import Fetcher
from .i18n import echo
from .normalize import norm_text, published_ts
from .relay import Relay
from .sources import olx

# ходовое почти в любой стране: с чего начать, пока своих поисков мало
POPULAR = ("iPhone 13", "iPhone 14", "iPhone 15", "iPhone 15 Pro", "Samsung Galaxy S23", "PlayStation 5", "Xbox Series S",
           "Nintendo Switch OLED", "Steam Deck", "AirPods Pro 2", "Apple Watch Series 9", "MacBook Air M1", "Dyson Airwrap", "RTX 3060")
LOTS = 60         # свежих объявлений на товар
FAILS = 2         # столько отказов подряд: площадка закрылась, больше её не трогаем
FAST, SLOW = 7, 21  # дней: «берут быстро» и «продаётся долго»
WEEK = 7 * life.DAY
SHOW = 60
EVERY = 900       # как часто проверять, не пора ли собрать за сегодня
_busy: set[str] = set()  # площадки, которые собираем прямо сейчас
_gate = threading.Lock()
_SERIES = re.compile(r"\bseries\s*([sx])\b", re.I)


def tracked(key: str) -> bool:
    """Видно ли на площадке, что объявление ушло."""
    return key == "avito" or key in olx.SITES


def _group(title: str) -> tuple[str, ...]:
    """Модель; Series S и X в общем ключе не различаются, а цены у них разные."""
    key, series = goods.key(title), _SERIES.search(title)
    return (*key, series[1].lower()) if key and key[0].startswith("xbox series") and series else key


_NAMES = {_group(name): name for name in POPULAR}


def gather(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, key: str, note: Callable[[str], None] = lambda text: None,
           relay: Relay | None = None) -> dict[str, Any]:
    """Свежие объявления ходовых товаров. По одному запросу на товар, при отказах останавливаемся."""
    with _gate:
        if key in _busy:
            raise ValueError("уже собираю, подожди")
        _busy.add(key)
    try:
        got = fails = asked = 0
        error = ""
        for n, name in enumerate(POPULAR, 1):
            note(f"смотрю {name}: {n} из {len(POPULAR)}")
            asked += 1
            try:
                found = list(itertools.islice(sources.fetch(key, fetcher, sources.simple_search(key, name, LOTS),
                                                            relay=relay, channel=cfg.avito_channel), LOTS))
            except Exception as exc:
                error, fails = str(exc)[:200] or type(exc).__name__, fails + 1
                if fails >= FAILS:
                    break
                continue
            fails = 0
            for item in hidden.clean(db, found):
                rub = fx.to_rub(item.price, item.currency)
                if rub and compare.relevant(item.title, name, []) and not compare.junk(item.title, name):
                    db.upsert_listing(item.to_row(), norm_text(item.title), rub)
                    got += 1
            life.sweep(db, key, f"{norm_text(name)}|", found)  # тот же ключ, что у обычного поиска по всей стране
        if error and not got:
            raise ValueError(f"{sources.REGISTRY[key].title} не отвечает, попробуй позже")
        db.set_meta(f"demand_at:{key}", str(int(time.time())))
        return {"got": got, "asked": asked, "error": error}
    finally:
        _busy.discard(key)


def _mood(pace: dict[str, Any] | None) -> str:
    if not pace or not (pace.get("days") or pace.get("over")):
        return ""
    if pace.get("over"):
        return "slow"
    return "fast" if pace["days"] <= FAST else "slow" if pace["days"] > SLOW else "normal"


def board(cfg: Config, db: Db, key: str) -> dict[str, Any]:
    """Модели одной площадки: сколько продают, почём, как быстро уходит и какая находка лучшая."""
    now = int(time.time())
    groups: dict[tuple[str, ...], flip.Items] = defaultdict(list)
    for item, rub in flip.sound(sections.known(db, key, fresh_since(cfg.match.get("max_age_days")))):
        if group := _group(item.title):
            groups[group].append((item, rub))
    gone: dict[tuple[str, ...], list[Any]] = defaultdict(list)
    for r in db.conn.execute("SELECT * FROM life WHERE source=? AND checked>?", (key, now - 180 * life.DAY)).fetchall():
        if group := _group(r["title"]):
            gone[group].append(r)
    # даты нужны только для «новых за сутки», у части площадок их нет
    born = {r["uid"]: published_ts(r["published_at"] or "") for r in db.conn.execute(
        "SELECT uid, published_at FROM listings WHERE source=?", (key,))}
    speed, bias = life.Pace(db, key), life.bias(db)
    rows: list[dict[str, Any]] = []
    for group, items in groups.items():
        if len(items) < flip.MIN_LIKE:
            continue
        pool = compare.drop_outliers(items)
        if len(pool) < flip.MIN_LIKE:
            continue
        deals = [(x, deal) for x, raw in flip.find(pool, {}, pool)
                 if raw["trust"] != "low" and life.worth(deal := life.honest(raw, speed.of(x.title), bias)) and deal["profit_rub"] > 0]
        deals.sort(key=lambda p: -p[1]["profit_rub"])
        seen = gone.get(group, [])
        pace = life.pace(seen)
        days = [ts for x, _ in items if (ts := born.get(x.uid))]
        rows.append({
            "name": _NAMES.get(group) or min((x.title for x, _ in items), key=len)[:60],
            "count": len(items), "median_rub": round(median([rub for _, rub in pool]) or 0),
            "fresh": sum(ts > now - life.DAY for ts in days) if days else None,
            "sold": sum(bool(r["gone"]) and r["gone"] > now - WEEK and r["gone"] - r["born"] < life.EXPIRY_DAYS * life.DAY for r in seen),
            "watching": len(seen), "pace": pace, "mood": _mood(pace), "deals": len(deals),
            "best": {"lot": listing_dict(db.get_listing(deals[0][0].uid)), "deal": deals[0][1]} if deals else None})
    rows.sort(key=lambda r: ({"fast": 0, "normal": 1, "": 2, "slow": 3}[r["mood"]],
                             -(r["best"]["deal"]["profit_rub"] if r["best"] else 0), -r["count"]))
    return {"source": key, "at": int(db.get_meta(f"demand_at:{key}") or 0), "tracked": tracked(key),
            "auto": db.get_meta("demand_auto") == key, "watching": sum(map(len, gone.values())), "rows": rows[:SHOW]}


def turn(db: Db, key: str, on: bool) -> None:
    """Собирать самому раз в сутки. Одна площадка: чужой сайт лишними запросами не грузим."""
    db.set_meta("demand_auto", key if on else "")


def watch(lot: Any, stop: threading.Event) -> None:
    """Раз в сутки повторить сбор, если его включили: пропажу видно только между двумя обходами."""
    while not stop.wait(EVERY):
        key, today = lot.db.get_meta("demand_auto"), time.strftime("%Y-%m-%d")
        if not key or key not in sources.REGISTRY or lot.db.get_meta("demand_day") == today:
            continue
        lot.db.set_meta("demand_day", today)  # и после отказа тоже: повторим завтра
        try:
            if time.time() - int(lot.db.get_meta(f"demand_at:{key}") or 0) > life.DAY / 2:
                gather(lot.cfg, lot.db, lot.fx, lot.fetcher, key, relay=lot.relay)
        except Exception as exc:  # фоновый сбор не должен ронять программу
            echo(f"спрос не обновлён: {type(exc).__name__}: {exc}")
