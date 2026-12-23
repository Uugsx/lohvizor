"""Что пользователь попросил больше не показывать: отдельные объявления и продавцы целиком."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .db import Db
from .models import Listing

PAGE = ""  # скрытое со страницы. Скрытое в боте хранится под номером чата


def seller_key(item: Listing) -> str:
    uid = (item.raw or {}).get("user_id")
    return f"seller:{item.source}:{uid}" if uid else ""


def keys(db: Db) -> set[str]:
    return {r["key"] for r in db.conn.execute("SELECT DISTINCT key FROM hidden").fetchall()}


def gone_keys(db: Db) -> set[str]:
    """Скрытое вместе с известными объявлениями скрытых продавцов: площадка называет продавца не каждый раз."""
    out = keys(db)
    for key in [k for k in out if k.startswith("seller:")]:
        _, source, who = key.split(":", 2)
        out |= {f"uid:{r['uid']}" for r in db.conn.execute("SELECT uid FROM listings WHERE source=? AND seller_id=?", (source, who)).fetchall()}
    return out


def blocked(item: Listing, gone: set[str]) -> bool:
    return bool(gone) and (f"uid:{item.uid}" in gone or seller_key(item) in gone)


def clean(db: Db, items: Iterable[Listing]) -> list[Listing]:
    gone = gone_keys(db)
    return [x for x in items if not blocked(x, gone)]


def row_blocked(row: Any, gone: set[str]) -> bool:
    return bool(gone) and (f"uid:{row['uid']}" in gone or bool(row["seller_id"]) and f"seller:{row['source']}:{row['seller_id']}" in gone)


def add(db: Db, uid: str, whole_seller: bool) -> str:
    """Ключ скрытого. Пусто, если объявления нет или площадка не сказала, кто продавец."""
    row = db.get_listing(uid)
    if not row or (whole_seller and not row["seller_id"]):
        return ""
    key = f"seller:{row['source']}:{row['seller_id']}" if whole_seller else f"uid:{uid}"
    db.execute("INSERT OR IGNORE INTO hidden (chat_id, key) VALUES (?,?)", (PAGE, key))
    return key


def restore(db: Db, key: str) -> None:
    db.execute("DELETE FROM hidden WHERE key=?", (key,))


def listed(db: Db) -> list[dict[str, Any]]:
    out = []
    for key in sorted(keys(db)):
        kind, _, rest = key.partition(":")
        if kind == "seller":
            source, _, who = rest.partition(":")
            row = db.conn.execute("SELECT seller FROM listings WHERE source=? AND seller_id=? AND seller<>'' LIMIT 1", (source, who)).fetchone()
            out.append({"key": key, "kind": kind, "source": source, "name": row["seller"] if row else "", "url": ""})
        else:
            row = db.get_listing(rest)
            out.append({"key": key, "kind": kind, "source": rest.partition(":")[0], "name": row["title"] if row else "", "url": row["url"] if row else ""})
    return out
