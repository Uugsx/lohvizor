"""Одинаковые фото у разных объявлений: чужой снимок часто берут мошенники.

Имя файла у перезалитого снимка новое, поэтому сравниваем саму картинку: сжимаем до 17×16 точек и
запоминаем, где соседняя точка светлее. Пережатие и другой размер такой отпечаток почти не меняют.
"""
from __future__ import annotations

import io
import ipaddress
import json
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlsplit

import requests
from PIL import Image

from .db import Db
from .i18n import echo

SIDE = 16
NEAR = 14            # столько из 256 точек может отличаться у одного и того же снимка
PLAIN = 24           # перепадов меньше: однотонная картинка, заглушка «нет фото»
CATALOG = 4          # столько объявлений с одним снимком (или он есть у магазина): это картинка из каталога
NONE = "-"           # фото нет или не открылось: второй раз не качаем
MAX_BYTES = 6_000_000
BATCH, EVERY, FRESH = 10, 60, 3 * 86400  # в фоне по 10 снимков в минуту и только у свежих объявлений
Image.MAX_IMAGE_PIXELS = 50_000_000


def mark(data: bytes) -> str:
    """Отпечаток картинки, 64 шестнадцатеричных знака. NONE, если картинка не открылась или однотонная."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.draft("L", (SIDE * 8, SIDE * 8))  # JPEG сразу читается мелким: быстрее в разы
            dots = img.convert("L").resize((SIDE + 1, SIDE), Image.Resampling.BILINEAR).tobytes()
    except Exception:  # битых и незнакомых картинок много, для нас они все «без фото»
        return NONE
    bits = 0
    for y in range(SIDE):
        for x in range(SIDE):
            at = y * (SIDE + 1) + x
            bits = bits << 1 | (dots[at] > dots[at + 1] + 1)
    return f"{bits:064x}" if bits.bit_count() >= PLAIN else NONE


def outside(url: str) -> bool:
    """Адрес из объявления чужой: во внутреннюю сеть по нему не ходим."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.scheme != "https" or "." not in host or host.endswith((".local", ".internal", ".localhost", ".lan")):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False


def load(url: str) -> bytes:
    with requests.get(url, timeout=8, stream=True, allow_redirects=False, headers={"User-Agent": "Mozilla/5.0"}) as r:
        if r.status_code != 200:
            return b""
        data: bytes = r.raw.read(MAX_BYTES + 1, decode_content=True)
        return data if len(data) <= MAX_BYTES else b""


def _one(url: str) -> str | None:
    """None: сеть не ответила, попробуем в другой раз."""
    if not outside(url):
        return NONE
    try:
        return mark(load(url))
    except Exception:
        return None


def scan(db: Db, uids: Iterable[str]) -> int:
    """Снять отпечатки там, где их ещё нет."""
    todo = []
    for uid in uids:
        row = db.conn.execute("SELECT images, look FROM listings WHERE uid=?", (uid,)).fetchone()
        if row and not row["look"]:
            todo.append((uid, (json.loads(row["images"] or "[]") or [""])[0]))
    if not todo:
        return 0
    with ThreadPoolExecutor(4) as pool:
        looks = list(pool.map(lambda x: _one(x[1]), todo))
    for (uid, _), look in zip(todo, looks, strict=True):
        if look:
            db.execute("UPDATE listings SET look=? WHERE uid=?", (look, uid))
    return len(todo)


def twins(db: Db, uids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """{uid: у скольких чужих объявлений то же фото и самое похожее из них}. Свои перезаливы не в счёт."""
    rows = [(r, int(r["look"], 16)) for r in db.conn.execute(
        "SELECT uid, source, title, url, city, seller, seller_id, is_business, look FROM listings WHERE look IS NOT NULL AND look<>?", (NONE,))]
    at = {r["uid"]: (r, bits) for r, bits in rows}
    out = {}
    for uid in uids:
        if uid not in at:
            continue
        me, bits = at[uid]
        same = [(gap, r) for r, other in rows
                if r["uid"] != uid and not _same_person(me, r) and (gap := (bits ^ other).bit_count()) <= NEAR]
        if same:
            near = min(same, key=lambda x: x[0])[1]
            out[uid] = {"n": len(same), "catalog": len(same) >= CATALOG or bool(me["is_business"] or near["is_business"]),
                        "title": near["title"], "url": near["url"], "city": near["city"] or "", "source": near["source"]}
    return out


def _same_person(a: Any, b: Any) -> bool:
    if a["seller_id"] and b["seller_id"] and a["source"] == b["source"]:
        return bool(a["seller_id"] == b["seller_id"])
    return bool(a["seller"]) and a["seller"] == b["seller"]


def watch(db: Db, stop: threading.Event) -> None:
    """Понемногу снимаем отпечатки свежих объявлений: чем их больше, тем чаще находятся копии."""
    while not stop.wait(EVERY):
        try:
            rows = db.conn.execute("SELECT uid FROM listings WHERE look IS NULL AND last_seen>? AND images LIKE '%http%'"
                                   " ORDER BY last_seen DESC LIMIT ?", (int(time.time()) - FRESH, BATCH)).fetchall()
            scan(db, [r["uid"] for r in rows])
        except Exception as exc:  # фоновая работа не должна ронять программу
            echo(f"фото не сравнились: {type(exc).__name__}: {exc}")
