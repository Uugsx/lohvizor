"""Реестр площадок: модуль на площадку, контракт в docs/SOURCES.md."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial

from ..config import Search, SourceQuery
from ..http_client import Fetcher
from ..models import Listing
from ..relay import Relay
from . import avito, kleinanzeigen, lalafo, listam, olx, somon, world

__all__ = ["REGISTRY", "Source", "avito", "fetch", "of_country", "olx", "parse_direction"]


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    country: str          # ISO-код, по нему выбирается маршрут доставки
    currency: str
    fetcher: Callable[..., Iterator[Listing]] | None = None  # None: olx и avito, см. fetch()
    details: bool = False  # площадка сообщает состояние и тип продавца
    city: bool = True      # в выдаче есть город


REGISTRY: dict[str, Source] = {s.key: s for s in (
    Source("olx", "OLX.uz", "UZ", "UZS", None, True),
    Source("avito", "Avito", "RU", "RUB"),
    *(Source(key, site.title, site.country, site.currency, partial(olx.fetch, site=site), True)
      for key, site in olx.SITES.items() if key != "olx"),
    Source("kleinanzeigen", "Kleinanzeigen", "DE", "EUR", kleinanzeigen.fetch),
    Source("lalafo", "Lalafo.kg", "KG", "KGS", lalafo.fetch),
    Source("listam", "List.am", "AM", "AMD", listam.fetch),
    Source("somon", "Somon.tj", "TJ", "TJS", somon.fetch),
    *(Source(key, site.title, site.country, site.currency, partial(world.fetch, site=site), city=site.city)
      for key, site in world.SITES.items()),
)}


def of_country(code: str) -> list[str]:
    return [s.key for s in REGISTRY.values() if s.country == code]


def parse_direction(direction: str) -> tuple[str, str]:
    """«olx2avito» -> (olx, avito)."""
    buy, _, sell = direction.partition("2")
    if buy not in REGISTRY or sell not in REGISTRY or buy == sell:
        raise ValueError(f"неизвестное направление: {direction}")
    return buy, sell


def fetch(key: str, fetcher: Fetcher, search: Search, relay: Relay | None = None,
          channel: str = "auto") -> Iterator[Listing]:
    if key == "avito":
        return avito.fetch(fetcher, search, relay=relay, channel=channel)
    if key == "olx":
        return olx.fetch(fetcher, search)
    run = REGISTRY[key].fetcher
    assert run is not None
    return run(fetcher, search)


def simple_search(key: str, query: str, limit: int, price_min: float | None = None,
                  price_max: float | None = None, city_id: int | None = None, city: str = "") -> Search:
    """Поиск по одной площадке: свежие первыми, цены в валюте площадки."""
    sq = SourceQuery(price_min=int(price_min) if price_min else None,
                     price_max=int(price_max) if price_max else None)
    search = Search(name="simple", query=query, limit=limit, city=city, sources={key: sq})
    if key == "avito":
        sq.location_id = city_id or avito.RUSSIA_ID
        sq.extra = {"sort": avito.SORT_DATE}
        search.avito = sq
    elif key == "olx":
        sq.city_id = city_id
        search.olx = sq
    return search
