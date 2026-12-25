"""Слежение на телефоне: бота там нет, вместо него Android время от времени будит программу на один обход.

Правила те же, что у бота: обходит он сам, а вместо Telegram карточки складываются в список уведомлений.
"""
from __future__ import annotations

import html
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import shops
from .bot import Bot
from .config import Config
from .db import Db
from .i18n import echo, english_payload

CHAT = "phone"     # «чат» слежений, созданных на телефоне
WORKERS = 4        # телефону хватит: обход идёт в фоне
SECONDS = 300      # Android даёт заданию десять минут, новые площадки начинаем только в первые пять
LONG = 400         # знаков в раскрытом уведомлении
_busy = threading.Lock()


def on() -> bool:
    return sys.platform == "android"


def _lines(text: str) -> list[str]:
    return [line for x in text.split("\n") if (line := html.unescape(re.sub(r"<[^>]+>", "", x)).strip())]


class Notes:
    """Вместо Telegram: те же вызовы, но карточка становится уведомлением."""

    def __init__(self) -> None:
        self.ready: list[dict[str, str]] = []

    def call(self, method: str, payload: dict[str, Any] | None = None, timeout: float = 20) -> dict[str, Any]:
        data = payload or {}
        lines = _lines(str(data.get("caption") or data.get("text") or ""))
        if method not in ("sendPhoto", "sendMessage") or not lines:
            return {"ok": True}
        rows = (data.get("reply_markup") or {}).get("inline_keyboard") or [[]]
        url = next((b["url"] for row in rows for b in row if b.get("url")), "")
        if len(lines) > 2 and url:  # объявление: заголовок и цена важнее того, откуда оно
            self.add(f"{lines[2]}, {lines[1]}", [lines[0], *lines[3:]], url)
        else:
            self.add(lines[0], lines[1:], url)
        return {"ok": True}

    def add(self, title: str, rest: list[str], url: str = "") -> None:
        self.ready.append({"title": title[:120], "text": "\n".join(rest)[:LONG], "url": url})

    def say(self, text: str) -> None:
        if lines := _lines(html.escape(text)):
            link = re.search(r"https?://\S+", text)
            self.add(lines[0], [x for x in lines[1:] if not x.startswith("http")], link[0] if link else "")


def wanted(db: Db) -> bool:
    """Есть ли за чем следить. Нет: телефон не будим."""
    return any(db.conn.execute(q).fetchone() for q in (
        f"SELECT 1 FROM subs WHERE active=1 AND chat_id='{CHAT}' LIMIT 1", "SELECT 1 FROM shop_items LIMIT 1", "SELECT 1 FROM shop_words LIMIT 1"))


def look(cfg: Config, db: Db, fetcher: Any, fx: Any, seconds: float = SECONDS) -> list[dict[str, str]]:
    """Один обход всего, за чем следят. Второй одновременно не начинаем."""
    if not _busy.acquire(blocking=False):
        return []
    try:
        notes, end = Notes(), time.monotonic() + seconds
        bot = Bot(cfg, db, fetcher, fx, notes, {CHAT})
        bot.send_gap = 0

        def one(source: str) -> None:
            if time.monotonic() < end:
                bot.scan_once(source)
        with ThreadPoolExecutor(WORKERS, thread_name_prefix="look") as pool:
            list(pool.map(one, sorted(bot.wanted_sources())))
        if time.monotonic() < end:
            try:
                shops.tick(db, fetcher, lambda text: notes.say(english_payload({"text": text})["text"] if cfg.lang == "en" else text))
            except Exception as exc:  # магазины не должны отнять найденное
                echo(f"цены в магазинах не обновлены: {type(exc).__name__}: {exc}")
        return notes.ready
    finally:
        _busy.release()
