"""Утренняя сводка: что выгодного появилось за сутки, что подешевело из сохранённого и что залежалось."""
from __future__ import annotations

import html
import json
import time
from collections.abc import Callable
from typing import Any

from . import life, sections, stock, zone
from .config import Config
from .db import Db, fresh_since
from .sources import REGISTRY, of_country

FROM_HOUR, TILL_HOUR = 9, 22  # компьютер включили позже девяти: пришлём тогда, но не ночью
DAY = 86400
TOP = 3
DROP = 0.97
TRIES = 12  # столько раз дошлём сводку чату, до которого она не дошла


def enabled(db: Db) -> bool:
    return db.get_meta("digest_off") != "1"


def turn(db: Db, on: bool) -> None:
    db.set_meta("digest_off", "" if on else "1")


def due(db: Db, now: float | None = None) -> bool:
    """Пора ли: раз в день, утром или когда включили компьютер."""
    at = time.localtime(now)
    return enabled(db) and FROM_HOUR <= at.tm_hour < TILL_HOUR and db.get_meta("digest_day") != time.strftime("%Y-%m-%d", at)


def done(db: Db, now: float | None = None) -> None:
    db.set_meta("digest_day", time.strftime("%Y-%m-%d", time.localtime(now)))


def owed(db: Db, now: float | None = None) -> dict[str, Any]:
    """Кому сегодняшняя сводка не дошла. Вчерашнюю не досылаем."""
    left = json.loads(db.get_meta("digest_left") or "{}")
    return left if left.get("day") == time.strftime("%Y-%m-%d", time.localtime(now)) and left.get("chats") else {}


def owe(db: Db, text: str, chats: list[str], tries: int, now: float | None = None) -> None:
    left = {"day": time.strftime("%Y-%m-%d", time.localtime(now)), "text": text, "chats": chats, "tries": tries} if chats and tries < TRIES else {}
    db.set_meta("digest_left", json.dumps(left, ensure_ascii=False))


def _link(title: str, url: str | None) -> str:
    text = html.escape(title[:80])
    return f'<a href="{html.escape(url)}">{text}</a>' if url and url.startswith("http") else text


def build(db: Db, cfg: Config, cash: Callable[[float | None], str]) -> str:
    """Текст в разметке Telegram. Пусто, если сказать нечего."""
    since, age = int(time.time()) - DAY, cfg.match.get("max_age_days")
    parts = [finds(db, cfg, cash, since, age), cheaper(db, cash, since), stale(db, cash, age)]
    body = "\n\n".join(p for p in parts if p)
    return f"<b>Доброе утро. Сводка за сутки</b>\n\n{body}\n\nВыключить сводку: /digest off" if body else ""


def finds(db: Db, cfg: Config, cash: Callable[[float | None], str], since: int, age: float | None) -> str:
    used = {k for r in db.conn.execute("SELECT source FROM subs WHERE active=1") for k in (r["source"] or "").split(",")}
    best, bias = [], life.bias(db)
    for key in dict.fromkeys([*of_country(cfg.home or zone.country()), *sorted(used)]):
        if key not in REGISTRY or REGISTRY[key].retail:
            continue
        new = {r["uid"] for r in db.conn.execute("SELECT uid FROM listings WHERE source=? AND first_seen>? AND last_seen>0", (key, since))}
        if not new:
            continue
        market, speed = sections.known(db, key, fresh_since(age)), life.Pace(db, key)
        for x, raw in sections.finds([p for p in market if p[0].uid in new], market, cfg.econ or {}):
            deal = life.honest(raw, speed.of(x.title), bias)
            if deal["trust"] != "low" and deal["profit_rub"] > 0 and life.worth(deal) and not db.has_deal(x.uid):
                best.append((deal["profit_rub"], x, deal))
    best.sort(key=lambda b: -b[0])
    lines = [f"{_link(x.title, x.url)} · цена {cash(d['buy_rub'])} · разница {cash(d['profit_rub'])}" for _, x, d in best[:TOP]]
    return "\n".join(["<b>Можно перепродать</b>", *lines]) if lines else ""


def cheaper(db: Db, cash: Callable[[float | None], str], since: int) -> str:
    lines = []
    for r in db.deals(10_000):
        if r["status"] != "work" or not r["price_rub"] or not r["price"]:
            continue
        log = [h for h in db.price_history(r["uid"]) if h["price"]]
        old = next((h["price"] for h in reversed(log) if h["ts"] <= since), None)  # цена сутки назад
        if old and r["price"] <= old * DROP:
            lines.append(f"{_link(r['title'] or r['uid'], r['url'])} · было {cash(r['price_rub'] * old / r['price'])} · стало {cash(r['price_rub'])}")
    return "\n".join(["<b>Подешевело из сохранённого</b>", *lines[:TOP]]) if lines else ""


def stale(db: Db, cash: Callable[[float | None], str], age: float | None) -> str:
    rows = sorted((r for r in stock.rows(db, age) if r["stale"]), key=lambda r: -r["days"])
    lines = [f"{_link(r['title'] or r['uid'], r['url'])} · лежит {r['days']} дн."
             + (f" · похожие по {cash(r['now_rub'])}" if r["now_rub"] else "") for r in rows[:TOP]]
    return "\n".join(["<b>Залежалось на складе</b>", *lines]) if lines else ""
