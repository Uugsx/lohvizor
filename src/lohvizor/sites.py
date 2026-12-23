"""Какие площадки отвечают. Итог пишется после каждого обращения и по кнопке «Проверить»."""
from __future__ import annotations

import itertools
import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import sources
from .db import Db
from .http_client import Fetcher
from .relay import Relay

PROBE = "iphone"  # продаётся на любой площадке


_CLOSED = re.compile(r"blocked 4\d\d|captcha", re.I)


def closed(key: str, error: str) -> bool:
    """Площадка отвечает отказом программам, а не молчит. У Avito отказ бывает временным."""
    return key != "avito" and bool(_CLOSED.search(error))


def note(db: Db, key: str, count: int, error: str = "") -> None:
    old = json.loads(db.get_meta(f"site:{key}") or "{}")
    now = int(time.time())
    db.set_meta(f"site:{key}", json.dumps({"at": now, "count": count, "error": error[:200],
                                           "ok_at": old.get("ok_at") if error else now}, ensure_ascii=False))


def state(db: Db) -> list[dict[str, Any]]:
    out = []
    for key, src in sources.REGISTRY.items():
        row = json.loads(db.get_meta(f"site:{key}") or "{}")
        kind = "unknown" if not row else "closed" if closed(key, row["error"]) else "bad" if row["error"] else "ok" if row["count"] else "empty"
        out.append({"source": key, "title": src.title, "country": src.country, "state": kind,
                    "needs": src.needs_key, "at": row.get("at"), "ok_at": row.get("ok_at"),
                    "count": row.get("count", 0), "error": row.get("error", "")})
    return out


def check(db: Db, fetcher: Fetcher, relay: Relay, channel: str, keys: list[str], step: Callable[[str], None]) -> list[dict[str, Any]]:
    def one(key: str) -> None:
        title = sources.REGISTRY[key].title
        try:
            offers = sources.fetch(key, fetcher, sources.simple_search(key, PROBE, 20), relay=relay, channel=channel)
            count = len(list(itertools.islice(offers, 20)))
        except Exception as exc:
            note(db, key, 0, str(exc) or type(exc).__name__)
            step(f"{title}: не ответила")
            return
        note(db, key, count)
        step(f"{title}: ответила")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(one, keys))
    return state(db)
