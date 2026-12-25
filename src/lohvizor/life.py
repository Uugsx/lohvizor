"""Как быстро уходят объявления: помним, когда каждое выложили и когда оно пропало с площадки.

Пропало не всегда значит продано, поэтому это оценка. Проверять умеем только OLX: у него есть открытый
адрес объявления. Ещё висящие объявления тоже учитываются (оценка Каплана-Мейера), иначе в расчёт попали бы
одни быстрые продажи.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from typing import Any

from . import compare, flags, flip, goods
from .analysis import median
from .db import Db
from .http_client import Fetcher
from .i18n import echo
from .models import Listing
from .normalize import published_ts
from .sources import olx

DAY = 86400
CHECK_AGAIN = 20 * 3600  # раз в сутки на объявление хватает
TRACK_DAYS = 45          # дольше не следим
EXPIRY_DAYS = 28         # через месяц OLX снимает объявление сам, это не продажа
MIN_DEALS = 5     # меньше продаж с прогнозом: поправку не считаем
LOWEST = 0.6      # сильнее оценку не режем: скорее всего, это редкие сделки
BATCH, EVERY = 15, 600   # 15 проверок каждые 10 минут: площадке это незаметно
MIN_GONE = 5             # меньше ушедших: срок не называем
MIN_PAGE = 10            # короче выдача: по ней не понять, что пропало
MISSES, MISS_GAP = 2, 3 * 3600  # два пропуска подряд с перерывом: один бывает из-за сбоя площадки
MIN_RISK = 3             # точки, где под наблюдением почти никого, оценку только портят


def check(db: Db, fetcher: Fetcher, limit: int = BATCH, stop: threading.Event | None = None, gap: float = 2.0) -> int:
    """Проверить давно не виденные объявления OLX. Возвращает, сколько пропало."""
    now, gone = int(time.time()), 0
    marks = ",".join("?" * len(olx.SITES))
    rows = db.conn.execute(
        f"SELECT l.* FROM listings l LEFT JOIN life f ON f.uid=l.uid WHERE l.source IN ({marks}) AND l.last_seen>0"
        " AND l.first_seen>? AND COALESCE(f.checked, l.first_seen)<? ORDER BY COALESCE(f.checked, l.first_seen) LIMIT ?",
        (*olx.SITES, now - TRACK_DAYS * DAY, now - CHECK_AGAIN, limit)).fetchall()
    for row in rows:
        if stop and stop.wait(gap):
            break
        alive = olx.alive(fetcher, row["ext_id"], olx.SITES[row["source"]])
        if alive is None:
            break  # нет связи: остальные проверим в другой раз
        if alive:
            db.track(row, gone=False)
        else:
            db.mark_gone(row["uid"])
            gone += 1
    return gone


def watch(db: Db, fetcher: Fetcher, stop: threading.Event) -> None:
    """Фоновый обход, пока программа запущена."""
    while not stop.wait(EVERY):
        try:
            check(db, fetcher, stop=stop)
        except Exception as exc:  # фоновая статистика не должна ронять программу
            echo(f"скорость продажи не обновлена: {type(exc).__name__}: {exc}")


def sweep(db: Db, source: str, scope: str, found: list[Listing]) -> int:
    """Что пропало из выдачи Avito между двумя одинаковыми поисками. Лишних запросов площадке не шлём.

    Выдача отсортирована по дате. Объявление свежее её старого края обязано в ней быть: нет два раза
    подряд с перерывом, значит снято или продано. Забронированное считаем ушедшим сразу.
    """
    stamps = sorted(ts for x in found if (ts := published_ts(x.published_at or "")))
    if source != "avito" or len(stamps) < MIN_PAGE:
        return 0
    now, gone, here = int(time.time()), 0, {x.uid for x in found}
    edge = stamps[len(stamps) // 5]  # самые старые в выдаче часто подняты за деньги, край по ним не меряем
    key = f"{source}|{scope}"
    for x in found:
        row = db.get_listing(x.uid)
        if row:
            db.track(row, gone=bool((x.raw or {}).get("reserved")))
    old = db.conn.execute("SELECT uid, miss, at FROM sweep WHERE scope=?", (key,)).fetchall()
    db.conn.executemany("INSERT INTO sweep (scope, uid, miss, at) VALUES (?,?,0,?) ON CONFLICT(scope, uid)"
                        " DO UPDATE SET miss=0, at=excluded.at", [(key, uid, now) for uid in here])
    db.conn.commit()
    for r in old:
        if r["uid"] in here or now - r["at"] < MISS_GAP:
            continue
        row = db.get_listing(r["uid"])
        fresh = row and (published_ts(row["published_at"] or "") or 0) >= edge
        if fresh and r["miss"] + 1 < MISSES:
            db.execute("UPDATE sweep SET miss=miss+1, at=? WHERE scope=? AND uid=?", (now, key, r["uid"]))
            continue
        if fresh:
            db.track(row, gone=True)
            gone += 1
        db.execute("DELETE FROM sweep WHERE scope=? AND uid=?", (key, r["uid"]))  # ушло или утонуло в старых
    return gone


def bias(db: Db) -> float | None:
    """За какую долю обещанного ты на деле продаёшь. None, пока сделок мало."""
    shares = [r["sell_rub"] / r["plan_rub"] for r in db.conn.execute(
        "SELECT sell_rub, plan_rub FROM deals WHERE status='sold' AND sell_rub>0 AND plan_rub>0").fetchall()]
    return min(1.0, max(LOWEST, median(shares) or 1.0)) if len(shares) >= MIN_DEALS else None


def honest(deal: dict[str, Any], speed: dict[str, Any] | None, bias: float | None = None) -> dict[str, Any]:
    """Оценка с поправкой на жизнь: по сколько такие уходили и насколько ты сам обычно ошибался. Только вниз."""
    out, sell, why = {**deal, "pace": speed}, float(deal["sell_rub"]), ""
    if speed and speed.get("price") and speed["price"] < sell:
        sell, why = float(speed["price"]), "gone"
    if bias and bias < 1:
        sell, why = sell * bias, "bias"
    if why:
        cut = deal["sell_rub"] - sell
        profit = round(deal["profit_rub"] - cut)
        out.update(sell_rub=round(sell), profit_rub=profit, cut=why, before_rub=deal["sell_rub"],
                   margin=round(profit / deal["buy_rub"], 4) if deal["buy_rub"] else 0.0)
    return out


def worth(deal: dict[str, Any]) -> bool:
    """После поправки ещё есть что заработать."""
    return "cut" not in deal or bool(deal["margin"] >= flip.MIN_MARGIN)


def pace(rows: list[sqlite3.Row] | list[dict[str, Any]]) -> dict[str, Any] | None:
    """{"days": за сколько уходит половина} или {"over": дольше скольких дней висят}. None, если данных мало."""
    seen = []
    for r in rows:
        end = ((r["gone"] or r["checked"]) - r["born"]) / DAY
        seen.append((max(0.0, (r["entry"] - r["born"]) / DAY), end, bool(r["gone"]) and end < EXPIRY_DAYS))
    sold = sum(x[2] for x in seen)
    left = 1.0
    for t in sorted({end for _, end, gone in seen if gone}):
        risk = sum(start <= t <= end for start, end, _ in seen)
        if risk < MIN_RISK:
            continue
        left *= 1 - sum(gone and end == t for _, end, gone in seen) / risk
        if left <= 0.5 and sold >= MIN_GONE:
            return {"days": max(1, round(t)), "gone": sold, "seen": len(seen)}
    long = sorted(end for _, end, _ in seen)
    over = long[len(long) // 2] if long else 0
    if left > 0.5 and len(seen) >= 2 * MIN_GONE and over >= 14:
        return {"over": int(over), "gone": sold, "seen": len(seen)}
    return None


class Pace:
    """Скорость для товаров одной площадки: по той же модели, а без модели по словам запроса."""

    def __init__(self, db: Db, source: str, query: str = "") -> None:
        self.query = query
        self.rows = db.conn.execute("SELECT f.*, l.price_rub, l.description, l.is_business FROM life f LEFT JOIN listings l ON l.uid=f.uid"
                                    " WHERE f.source=? AND f.checked>?",
                                    (source, int(time.time()) - 180 * DAY)).fetchall()
        self.known: dict[Any, dict[str, Any] | None] = {}
        self.priced: dict[Any, float | None] = {}

    def price(self, title: str) -> float | None:
        """По сколько просили те, что уже ушли: ближе к настоящей цене, чем у тех, что ещё висят."""
        key = (goods.key(title), flip.memory(title))
        if not key[0]:
            return None
        if key not in self.priced:
            sold = [r["price_rub"] for r in self.rows if r["gone"] and r["price_rub"] and not r["is_business"]
                    and r["gone"] - r["born"] < EXPIRY_DAYS * DAY and (goods.key(r["title"]), flip.memory(r["title"])) == key
                    and not flags.bad(r["title"], r["description"] or "")]
            self.priced[key] = median(sold) if len(sold) >= MIN_GONE else None
        return self.priced[key]

    def of(self, title: str) -> dict[str, Any] | None:
        key = goods.key(title)
        if not key and not self.query:
            return None
        if key not in self.known:
            self.known[key] = pace([r for r in self.rows if (
                goods.key(r["title"]) == key if key
                else compare.relevant(r["title"], self.query, []))])
        speed, price = self.known[key], self.price(title)
        return {**(speed or {}), "price": round(price)} if price else speed
