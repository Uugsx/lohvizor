"""Цены в магазинах: слежение за товаром по ссылке и скидки по словам.

Цену берём из разметки страницы, которую магазин сам делает для поисковиков. Крупные магазины программы не
пускают, защиту не обходим: скидки оттуда приходят из открытой ленты Pepper.ru, где их публикуют люди.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import compare
from .db import Db
from .http_client import Fetcher
from .i18n import echo
from .normalize import norm_text

CLOSED = ("ozon.ru", "wildberries.ru", "wb.ru", "market.yandex.ru", "dns-shop.ru", "citilink.ru", "mvideo.ru", "megamarket.ru",
          "technopark.ru", "vseinstrumenti.ru", "sportmaster.ru", "onlinetrade.ru", "goldapple.ru")
PEPPER = "https://www.pepper.ru"
PAGES = 4                # по 20 свежих скидок на странице
CHECK_AGAIN = 6 * 3600   # цену товара смотрим четыре раза в сутки
DEALS_AGAIN = 1800
TICK = 300
DROP = 0.99              # дешевле хотя бы на 1%, иначе не беспокоим
KEEP_DAYS = 30
LIMIT = 50               # больше товаров не держим: магазины не должны нас заметить
GUARD = re.compile(r"проверка браузера|checking (?:your )?(?:browser|device)|captcha|qrator|servicepipe", re.I)  # заглушка вместо страницы
Say = Callable[[str], None]


class ShopError(ValueError):
    """Понятная человеку причина, почему цену не взять."""


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def check_url(url: str) -> str:
    """Только обычные сайты: ссылка на роутер или соседний компьютер программе ни к чему."""
    parts = urlsplit(url.strip())
    host = host_of(url)
    if parts.scheme not in ("http", "https") or "." not in host or parts.username or parts.port not in (None, 80, 443):
        raise ShopError("нужна ссылка на страницу товара, например https://…")
    if any(host == x or host.endswith("." + x) for x in CLOSED):
        raise ShopError(f"{host} не пускает программы. Впиши товар в «Скидки по словам»: скидки оттуда публикуют на Pepper")
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError:
        raise ShopError(f"сайт {host} не найден") from None
    if not found or not all(ipaddress.ip_address(str(ip).split("%")[0]).is_global for ip in found):
        raise ShopError("нужна ссылка на страницу товара, например https://…")
    return url.strip()


def _nodes(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for key in ("@graph", "mainEntity", "hasVariant"):
            yield from _nodes(value.get(key))
    elif isinstance(value, list):
        for x in value:
            yield from _nodes(x)


def _number(value: Any) -> float | None:
    """«12.990 ₽», «$1,099», «1.299,00», «1,299.00», «12 990,50»: точка и запятая бывают и дробью, и разрядом."""
    if isinstance(value, int | float):
        return float(value) or None
    text = re.sub(r"[^\d.,]", "", str(value or "")).strip(".,")
    if "." in text and "," in text:  # дробь отделяет тот знак, что правее
        comma = text.rfind(",") > text.rfind(".")
        text = text.replace(".", "").replace(",", ".") if comma else text.replace(",", "")
    elif re.fullmatch(r"[1-9]\d{0,2}(?:[.,]\d{3})+", text):  # ровно по три цифры: разряды
        text = re.sub(r"[.,]", "", text)
    else:
        text = text.replace(",", ".")
    try:
        return float(text) or None
    except ValueError:
        return None


def _is(node: dict[str, Any], kind: str) -> bool:
    types = node.get("@type")
    return kind in (types if isinstance(types, list) else [types])


def read(html: str) -> dict[str, Any] | None:
    """{title, price, currency, in_stock} из разметки страницы товара. None, если цены в ней нет."""
    soup = BeautifulSoup(html, "lxml")

    def meta(*names: str) -> str:
        for name in names:
            tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"itemprop": name})
            if tag and tag.get("content"):
                return str(tag["content"]).strip()
        return ""

    heading = soup.find("h1")
    title = (heading.get_text(" ", strip=True) if heading else "") or meta("og:title") or (soup.title.get_text(strip=True) if soup.title else "")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "", strict=False)
        except ValueError:
            continue
        for node in _nodes(data):
            if not (_is(node, "Product") or _is(node, "ProductGroup")):
                continue
            offers = node.get("offers")
            rows = [x for x in (offers if isinstance(offers, list) else [offers]) if isinstance(x, dict)]
            priced = [(p, x) for x in rows if (p := _number(x.get("price") or x.get("lowPrice")))]
            if priced:
                price, best = min(priced, key=lambda x: x[0])
                return {"title": str(node.get("name") or title)[:300], "price": price, "currency": _currency(best.get("priceCurrency")),
                        "in_stock": not re.search(r"OutOfStock|SoldOut|Discontinued", str(best.get("availability") or ""))}
    tag = soup.select_one('[itemprop="price"]')
    plain = _number((tag.get("content") or tag.get_text()) if tag else "") or _number(meta("product:price:amount", "og:price:amount"))
    if not plain:
        return None
    stock = soup.select_one('[itemprop="availability"]')
    return {"title": title[:300], "price": plain, "currency": _currency(meta("priceCurrency", "product:price:currency")),
            "in_stock": not re.search(r"OutOfStock|SoldOut", str(stock.get("href") or stock.get("content") or "") if stock else "")}


def _currency(value: Any) -> str:
    code = str(value or "").strip().upper()
    return code if re.fullmatch(r"[A-Z]{3}", code) and code != "RUR" else "RUB"


def look(fetcher: Fetcher, url: str) -> dict[str, Any]:
    host = host_of(check_url(url))
    try:
        r = fetcher.get(url)
    except RuntimeError as exc:
        text = str(exc)
        if re.search(r"blocked|HTTP 401", text):
            raise ShopError(f"{host} не пускает программы") from None
        raise ShopError("такой страницы больше нет" if re.search(r"HTTP (404|410)", text) else f"{host} не ответил") from None
    check_url(str(r.url))  # магазин мог перенаправить куда угодно
    found = read(r.text)
    if not found and len(r.text) < 30_000 and GUARD.search(r.text):
        raise ShopError(f"{host} не пускает программы")
    if not found:
        raise ShopError(f"на странице {host} не вижу цены. Нужна ссылка на один товар, а не на раздел")
    return found


# ---------- товары по ссылке ----------
def add(db: Db, fetcher: Fetcher, url: str, target: float | None) -> int:
    url = check_url(url)
    old = db.conn.execute("SELECT id FROM shop_items WHERE url=?", (url,)).fetchone()
    if old:
        db.execute("UPDATE shop_items SET target=? WHERE id=?", (target, old["id"]))
        return int(old["id"])
    if db.conn.execute("SELECT COUNT(*) n FROM shop_items").fetchone()["n"] >= LIMIT:
        raise ShopError(f"уже слежу за {LIMIT} товарами, убери лишние")
    found, now = look(fetcher, url), int(time.time())
    cur = db.execute("INSERT INTO shop_items (url, shop, title, price, currency, in_stock, target, added, checked) VALUES (?,?,?,?,?,?,?,?,?)",
                     (url, host_of(url), found["title"], found["price"], found["currency"], int(found["in_stock"]), target, now, now))
    item = int(cur.lastrowid or 0)
    db.execute("INSERT INTO shop_prices (item_id, price, ts) VALUES (?,?,?)", (item, found["price"], now))
    return item


def remove(db: Db, item: int) -> None:
    db.execute("DELETE FROM shop_prices WHERE item_id=?", (item,))
    db.execute("DELETE FROM shop_items WHERE id=?", (item,))


def _money(value: float, currency: str) -> str:
    return f"{value:,.0f}".replace(",", " ") + " " + {"RUB": "₽"}.get(currency, currency)


def worth_telling(row: sqlite3.Row, found: dict[str, Any]) -> bool:
    """С целью пишем один раз, когда цена до неё дошла. Без цели о каждом заметном снижении."""
    price, old = found["price"], row["price"]
    if not found["in_stock"]:
        return False
    if row["target"]:
        return price <= row["target"] and (old > row["target"] or not row["in_stock"])
    return price <= old * DROP or not row["in_stock"]


def check(db: Db, fetcher: Fetcher, say: Say, every: int = CHECK_AGAIN, stop: threading.Event | None = None) -> int:
    """Проверить товары, которые давно не смотрели. Возвращает, сколько проверено."""
    done = 0
    for row in db.conn.execute("SELECT * FROM shop_items WHERE checked<=? OR ?=0 ORDER BY checked", (int(time.time()) - every, every)).fetchall():
        if stop and stop.is_set():
            break
        now = int(time.time())
        # бот и страница могут работать отдельными процессами: товар берёт тот, кто успел первым
        if not db.execute("UPDATE shop_items SET checked=? WHERE id=? AND checked=?", (max(now, row["checked"] + 1), row["id"], row["checked"])).rowcount:
            continue
        done += 1
        try:
            found = look(fetcher, row["url"])
        except ShopError as exc:
            db.execute("UPDATE shop_items SET error=? WHERE id=?", (str(exc), row["id"]))
            continue
        if found["price"] != row["price"]:
            db.execute("INSERT INTO shop_prices (item_id, price, ts) VALUES (?,?,?)", (row["id"], found["price"], now))
        db.execute("UPDATE shop_items SET price=?, currency=?, in_stock=?, error='' WHERE id=?",
                   (found["price"], found["currency"], int(found["in_stock"]), row["id"]))
        if worth_telling(row, found):
            was = f", было {_money(row['price'], row['currency'])}" if found["price"] < row["price"] else ", снова в наличии"
            say(f"🏷 {row['title']}\n{row['shop']}: {_money(found['price'], found['currency'])}{was}\n{row['url']}")
    return done


# ---------- скидки по словам ----------
def parse_deals(html: str) -> list[dict[str, Any]]:
    out = []
    for card in BeautifulSoup(html, "lxml").select("article[data-gtm-deal-id]"):
        link = str(card.get("data-permalink") or "").strip("/")
        titles = [a.get_text(" ", strip=True) for a in card.select("a[href]") if str(a["href"]).strip("/") == link]
        title = next((x for x in titles if x), "")
        if not link or not title:
            continue
        # цены стоят отдельными надписями: «383₽», «648₽». Рубли в описании целиком такой надписью не бывают
        prices = [p for text in card.stripped_strings if re.fullmatch(r"\d[\d\s]*₽", text) and (p := _number(re.sub(r"\s", "", text)))]
        out.append({"id": str(card["data-gtm-deal-id"]), "title": title[:300], "store": str(card.get("data-gtm-store") or ""),
                    "price": prices[0] if prices else None, "old_price": prices[1] if len(prices) > 1 else None, "url": f"{PEPPER}/{link}"})
    return out


def fits(word: sqlite3.Row, title: str, price: float | None) -> bool:
    return compare.relevant(title, word["words"], []) and (not word["max_rub"] or (price is not None and price <= word["max_rub"]))


def collect(db: Db, fetcher: Fetcher, say: Say, every: int = DEALS_AGAIN) -> int:
    """Забрать свежие скидки и сообщить о подходящих. Возвращает, сколько новых."""
    now = int(time.time())
    db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('pepper_at', '0')")
    if not db.execute("UPDATE meta SET value=? WHERE key='pepper_at' AND CAST(value AS INTEGER)<=?", (str(now), now - every)).rowcount:
        return 0
    words = db.conn.execute("SELECT * FROM shop_words").fetchall()
    fresh = 0
    for page in range(1, PAGES + 1):
        deals = parse_deals(fetcher.get(f"{PEPPER}/new", params={"page": page}).text)
        new = [x for x in deals if db.execute(
            "INSERT OR IGNORE INTO shop_deals (id, title, store, price, old_price, url, ts) VALUES (?,?,?,?,?,?,?)",
            (x["id"], x["title"], x["store"], x["price"], x["old_price"], x["url"], now)).rowcount]
        fresh += len(new)
        for x in new:
            hit = next((w for w in words if fits(w, x["title"], x["price"])), None)
            if hit:
                price = _money(x["price"], "RUB") if x["price"] else "цена по ссылке"
                was = f", было {_money(x['old_price'], 'RUB')}" if x["old_price"] else ""
                say(f"🔥 {x['title']}\n{x['store'] or 'магазин'}: {price}{was}\n{x['url']}")
        if not new:
            break
    db.execute("DELETE FROM shop_deals WHERE ts<?", (now - KEEP_DAYS * 86400,))
    return fresh


def add_words(db: Db, words: str, max_rub: float | None) -> int:
    if not norm_text(words):
        raise ShopError("впиши товар словами, например «наушники akg»")
    from .bot import split_filters  # бот опирается на этот модуль
    query, price, _, _ = split_filters(words, "RUB", city=False)
    if price and price[1] and price[2] == "RUB":  # «iphone 13 до 50 тыс»: это «Не дороже», а не слова
        words, max_rub = query, max_rub or price[1]
    old = next((r for r in db.conn.execute("SELECT id, words FROM shop_words").fetchall() if norm_text(r["words"]) == norm_text(words)), None)
    if old:
        db.execute("UPDATE shop_words SET max_rub=? WHERE id=?", (max_rub, old["id"]))
        return int(old["id"])
    return int(db.execute("INSERT INTO shop_words (words, max_rub, added) VALUES (?,?,?)", (words.strip(), max_rub, int(time.time()))).lastrowid or 0)


def state(db: Db) -> dict[str, Any]:
    items = []
    for r in db.conn.execute("SELECT * FROM shop_items ORDER BY id DESC").fetchall():
        log = [x["price"] for x in db.conn.execute("SELECT price FROM shop_prices WHERE item_id=? ORDER BY ts, rowid", (r["id"],)).fetchall()]
        items.append({**dict(r), "in_stock": bool(r["in_stock"]), "first": log[0] if log else None, "low": min(log, default=None)})
    deals = db.conn.execute("SELECT * FROM shop_deals ORDER BY CAST(id AS INTEGER) DESC").fetchall()

    def near(w: sqlite3.Row) -> list[dict[str, Any]]:
        """Ни одного точного совпадения: показываем свежее по отдельным словам, чтобы вкладка не выглядела пустой."""
        parts = [norm_text(t)[:6] for t in w["words"].split() if len(norm_text(t)) > 3] or [norm_text(w["words"])]
        return [dict(x) for x in deals
                if any(p and p in norm_text(x["title"]) for p in parts)][:3]

    words = [{**dict(w), "found": [dict(x) for x in deals if fits(w, x["title"], x["price"])][:20]}
             for w in db.conn.execute("SELECT * FROM shop_words ORDER BY id DESC").fetchall()]
    for w in words:
        w["near"] = [] if w["found"] else near(w)
    return {"items": items, "words": words, "deals": len(deals), "deals_at": int(db.get_meta("pepper_at") or 0)}


def tick(db: Db, fetcher: Fetcher, say: Say, stop: threading.Event | None = None) -> None:
    check(db, fetcher, say, stop=stop)
    if db.conn.execute("SELECT 1 FROM shop_words LIMIT 1").fetchone():
        collect(db, fetcher, say)


def watch(db: Db, fetcher: Fetcher, say: Say, stop: threading.Event) -> None:
    """Фоновый обход, пока программа запущена."""
    while not stop.wait(TICK):
        try:
            tick(db, fetcher, say, stop)
        except Exception as exc:  # магазины не должны ронять программу
            echo(f"цены в магазинах не обновлены: {type(exc).__name__}: {exc}")
