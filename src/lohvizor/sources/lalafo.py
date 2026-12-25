"""Lalafo.kg (Кыргызстан): JSON поиска, тот же, что у сайта."""
from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .common import leaf

SOURCE = "lalafo"
CURRENCY = "KGS"
SITE = "https://lalafo.kg"
HEADERS = {"Accept": "application/json", "country-id": "12", "device": "pc", "language": "ru_RU"}


def parse(payload: dict[str, Any]) -> list[Listing]:
    out = []
    for it in payload.get("items") or []:
        title = " ".join(str(it.get("title") or "").split())
        if not title or not it.get("id") or not it.get("url"):
            continue
        user = it.get("user") or {}
        images = [i.get("original_url") or i.get("thumbnail_url") for i in it.get("images") or []]
        ts = it.get("created_time")
        out.append(Listing(
            source=SOURCE, ext_id=str(it["id"]), title=title[:200], url=SITE + it["url"],
            price=float(it["price"]) if it.get("price") else None,
            currency=it.get("currency") or CURRENCY, city=str(it.get("city") or ""),
            seller=str(user.get("username") or ""), is_business=bool(user.get("pro")),
            description=str(it.get("description") or "")[:2000], images=[i for i in images if i][:5],
            published_at=datetime.fromtimestamp(ts, UTC).isoformat() if ts else "",
            raw={"user_id": it.get("user_id")}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    sq = search.source_query(SOURCE)
    params: dict[str, Any] = {"q": search.query, "page": 1, "per-page": min(search.limit, 50),
                              "expand": "url", "sort_by": "newest"}
    if sq.price_min:
        params["price[from]"] = int(sq.price_min)
    if sq.price_max:
        params["price[to]"] = int(sq.price_max)
    yield from leaf(lambda n: parse(fetcher.get_json(f"{SITE}/api/search/v3/feed/search", params={**params, "page": n},
                                                     headers=HEADERS)), search)
