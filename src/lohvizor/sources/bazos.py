"""Bazoš.sk и Bazoš.cz: обычный HTML, без ключа и браузера.

Поиск по всему сайту (`?hledat=`) закрыт в robots.txt, а страница слов внутри раздела
(`mobil.bazos.sk/inzeraty/iphone-13/`) открыта. Поэтому смотрим разделы по очереди: телефоны,
приставки и машины ищем сразу в своём, остальное там, где такое продают чаще.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from ..normalize import is_car
from .common import HTML_HEADERS, price_text

CURRENCY = {"sk": "EUR", "cz": "CZK"}
_PHONE = re.compile(r"(?<!\w)(?:iphone|galaxy|samsung|xiaomi|redmi|poco|pixel|honor|huawei|realme|oneplus|motorola|nokia|airpods|(?:apple\s+)?watch|ipad)", re.I)
_PC = re.compile(r"(?<!\w)(?:play\s?station|ps\s?[1-5](?!\d)|xbox|nintendo|switch|steam\s?deck|macbook|imac|laptop|notebook|thinkpad|rtx|gtx|ryzen|monitor)", re.I)
# у словацкого и чешского сайтов разделы зовутся по-разному
_REST = {"sk": ("elektro", "dom", "sport", "nabytok", "deti", "oblecenie", "foto", "ostatne"),
         "cz": ("elektro", "dum", "sport", "nabytek", "deti", "obleceni", "foto", "ostatni")}
_DATE = re.compile(r"\[(\d{1,2})\.(\d{1,2})\.\s*(\d{4})\]")
_ID = re.compile(r"/inzerat/(\d+)/")


def rooms(query: str, zone: str) -> tuple[str, ...]:
    """Разделы, где такая вещь лежит."""
    if _PHONE.search(query):
        return ("mobil",)
    if _PC.search(query):
        return ("pc",)
    return ("auto",) if is_car(query) else _REST[zone]


def slug(query: str) -> str:
    plain = unicodedata.normalize("NFKD", query.lower()).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", plain))


def parse(html: str, key: str, base: str) -> list[Listing]:
    zone = key.removeprefix("bazos_")
    out = []
    for card in BeautifulSoup(html, "lxml").select("div.inzeraty"):
        link = card.select_one("h2 a[href]")
        found = _ID.search(str(link["href"])) if link else None
        if not link or not found:
            continue
        cost, place, image = card.select_one(".inzeratycena"), card.select_one(".inzeratylok"), card.select_one("img.obrazek[src]")
        price, currency = price_text(cost.get_text(" ", strip=True) if cost else "", CURRENCY[zone])
        when = _DATE.search(card.get_text(" ", strip=True))
        about = card.select_one(".popis")
        out.append(Listing(
            source=key, ext_id=found[1], title=link.get_text(" ", strip=True), url=base + str(link["href"]),
            price=price, currency=currency, city=next(place.stripped_strings, "") if place else "",
            description=about.get_text(" ", strip=True)[:2000] if about else "",
            images=[str(image["src"])] if image and str(image["src"]).startswith("https://") else [],
            published_at=f"{when[3]}-{int(when[2]):02}-{int(when[1]):02}" if when else "", raw={}))
    return out


def fetch(fetcher: Fetcher, search: Search, key: str) -> Iterator[Listing]:
    zone, words, limits = key.removeprefix("bazos_"), slug(search.query), search.source_query(key)
    if not words:
        return
    sent, seen = 0, set()
    for room in rooms(search.query, zone):
        base = f"https://{room}.bazos.{zone}"
        try:
            html = fetcher.get(f"{base}/inzeraty/{words}/", headers=HTML_HEADERS).text
        except RuntimeError as exc:
            if "404" in str(exc):  # в этом разделе такого не продают
                continue
            raise
        for item in parse(html, key, base):
            low, high = limits.price_min, limits.price_max
            if item.ext_id in seen or (low and (item.price or 0) < low) or (high and (item.price or high + 1) > high):
                continue
            seen.add(item.ext_id)
            yield item
            sent += 1
            if sent >= search.limit:
                return
