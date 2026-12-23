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

from . import compare, goods
from .db import Db
from .http_client import Fetcher
from .sources import olx

DAY = 86400
CHECK_AGAIN = 20 * 3600  # раз в сутки на объявление хватает
TRACK_DAYS = 45          # дольше не следим
EXPIRY_DAYS = 28         # через месяц OLX снимает объявление сам, это не продажа
BATCH, EVERY = 15, 600   # 15 проверок каждые 10 минут: площадке это незаметно
MIN_GONE = 5             # меньше ушедших: срок не называем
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
            print(f"скорость продажи не обновлена: {type(exc).__name__}: {exc}")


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
        self.rows = db.conn.execute("SELECT * FROM life WHERE source=? AND checked>?",
                                    (source, int(time.time()) - 180 * DAY)).fetchall()
        self.known: dict[Any, dict[str, Any] | None] = {}

    def of(self, title: str) -> dict[str, Any] | None:
        key = goods.key(title)
        if not key and not self.query:
            return None
        if key not in self.known:
            self.known[key] = pace([r for r in self.rows if (
                goods.key(r["title"]) == key if key
                else compare.relevant(r["title"], self.query, []))])
        return self.known[key]
