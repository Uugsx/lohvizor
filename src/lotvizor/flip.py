"""Перепродажа у себя: за сколько уйдёт объявление на той же площадке и что останется."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from . import flags, goods
from .analysis import median
from .econ import counted, rates
from .models import Listing
from .normalize import condition_kind, norm_text, specs

MIN_LIKE = 5      # меньше похожих: цену продажи не называем
MIN_MARGIN = 0.05  # прибыль в пару процентов съест первый же торг
USUAL = "Рыночная цена"  # плашка Avito: цена обычная
STUB = 0.02       # «1 ₽», «100 ₽» за телефон: цену просто не назвали
DOUBT = 0.65      # дешевле 65% цены продажи: чаще поломка, залог или обман
SOME_LIKE = 8    # меньше похожих: оценка уже не «надёжная»
WIDE = 0.35      # разброс цен средней половины объявлений: рынок неровный
WISH = 0.15      # сколько хотим заработать, когда советуем цену для торга
OPENING = 0.93   # первое предложение: чуть ниже предела, продавцу есть куда подвинуться
REPAIR_MARGIN = 0.3  # сломанное: меньше этого съест ремонт
BAIT = 0.1       # дешевле 10% исправного: запчасть или приманка
SHOW = 40        # с запасом: расходы страница вычитает сама и часть отсеет

Items = list[tuple[Listing, float]]

_MEMORY = re.compile(r"(?<![\d.])(64|128|256|512|1024)(?!\d)")


def memory(title: str) -> str:
    """Память из названия: «128GB», «128 гб» и просто «iPhone 13 128»."""
    found = sorted(s[4:] for s in specs(title) if s.startswith("mem:"))
    if found:
        return found[0]
    bare = _MEMORY.search(title)
    return f"{bare[1]}g" if bare else ""


def sound(items: Iterable[tuple[Listing, float]]) -> Items:
    """Без сломанных, заблокированных и копий: они и сами не находка, и рыночную цену занижают."""
    return [p for p in items if not flags.bad(p[0].title, p[0].description)]


def same_model(market: Items, title: str) -> Items:
    """Та же модель и вариант. Пусто, если модель в названии не распознана."""
    key = goods.key(title)
    return [p for p in market if goods.key(p[0].title) == key] if key else []


def offer(ask: float, sell: float, costs: float = 0.0) -> dict[str, int]:
    """С какой цены начать торг и выше какой не брать, чтобы заработать WISH. Те же числа считает страница."""
    top = min(ask, (sell - costs) / (1 + WISH))
    return {"start_rub": round(top * OPENING), "top_rub": round(top)}


def repairs(items: Items, market: Items, econ: dict[str, Any] | None = None) -> list[tuple[Listing, dict[str, Any]]]:
    """Сломанное, которое дешевле исправного настолько, что есть место на ремонт. Блокировку ремонт не лечит."""
    pool, out = sound(market), []
    for item, rub in items:
        kinds = {kind for kind, _ in flags.find(f"{item.title}\n{item.description}")}
        if flags.BROKEN not in kinds or kinds & (flags.BAD - {flags.BROKEN}):
            continue
        deal = estimate(item, rub, pool, econ or {}, broken=True)
        if deal and rub >= deal["sell_rub"] * BAIT and deal["margin"] >= REPAIR_MARGIN:
            out.append((item, deal))
    out.sort(key=lambda x: -x[1]["profit_rub"])
    return out[:SHOW]


def trust(like: int, exact: bool, prices: list[float], doubtful: bool, warned: bool) -> tuple[str, list[str]]:
    """Насколько верить оценке: high, medium или low, и что её портит."""
    middle = median(prices) or 1
    spread = (prices[len(prices) * 3 // 4] - prices[len(prices) // 4]) / middle
    why = [name for name, on in (("cheap", doubtful), ("flags", warned), ("few", like < SOME_LIKE),
                                 ("spread", spread > WIDE), ("memory", not exact)) if on]
    return "low" if doubtful or len(why) > 2 else "medium" if why else "high", why


def estimate(item: Listing, buy_rub: float, market: Items, econ: dict[str, Any], broken: bool = False) -> dict[str, Any] | None:
    """Оценка по похожим объявлениям. None, если похожих мало или сам товар сломан."""
    seen = flags.public(item.title, item.description)
    if not broken and any(f["level"] == "bad" for f in seen):
        return None
    like = [(x, rub) for x, rub in market
            if x.uid != item.uid and not same_seller(item, x)]
    exact = False
    size = memory(item.title)
    if size:
        same = [p for p in like if memory(p[0].title) == size]
        if len(same) >= MIN_LIKE:
            like, exact = same, True
    # новое в коробке и цены магазинов завышают выручку. «Новым» часто помечают и б/у,
    # поэтому даже такое объявление сравниваем с б/у: перепроданное за новое не возьмут
    scope = "country"
    for narrow in (lambda x: condition_kind(x.condition, x.title) != "new",
                   lambda x: not x.is_business):
        rest = [p for p in like if narrow(p[0])]
        if len(rest) >= MIN_LIKE:
            like = rest
    town = norm_text(item.city)
    near = [p for p in like if town and norm_text(p[0].city) == town]
    if len(near) >= MIN_LIKE:
        like, scope = near, "city"
    if len(like) < MIN_LIKE:
        return None
    prices = sorted(rub for _, rub in like)
    # память не названа или таких мало: считаем по дешёвой четверти, а не по середине
    sell = (median(prices) or 0) if exact else prices[len(prices) // 4]
    use = counted(econ, ())  # пока расходы не выбраны, это чистая разница цен
    fees_pct, reserve_pct = rates(econ)
    fees = sell * fees_pct if "fees" in use else 0.0
    reserve = sell * reserve_pct if "reserve" in use else 0.0
    profit = sell - buy_rub - fees - reserve
    doubtful = buy_rub < sell * DOUBT
    level, why = trust(len(like), exact, prices, doubtful, bool(seen))
    if (item.raw or {}).get("mark") == USUAL:  # площадка видит больше сделок, чем мы: раз она против, оценка не надёжная
        level, why = ("medium" if level == "high" else level), [*why, "site"]
    return {"buy_rub": round(buy_rub), "sell_rub": round(sell), "fees_rub": round(fees), "reserve_rub": round(reserve),
            "profit_rub": round(profit), "margin": round(profit / buy_rub, 4) if buy_rub else 0.0,
            "like": len(like), "scope": scope, "city": item.city if scope == "city" else "",
            "exact": exact, "doubtful": doubtful, "trust": level, "why": why}


def same_seller(a: Listing, b: Listing) -> bool:
    """По номеру профиля, если площадка его дала: Иванов на Avito много."""
    one, two = ((x.raw or {}).get("user_id") for x in (a, b))
    return one == two if one and two else bool(a.seller) and a.seller == b.seller


def verdict(item: Listing, rub: float, pool: Items, near: Items | None = None) -> dict[str, Any]:
    """Почему объявление попало или не попало в находки. pool уже без сломанных и копий.
    near: все похожие до отсева по цене. Их цены покажем, если для оценки похожих мало."""
    if flags.bad(item.title, item.description):
        return {"why": "flag"}
    deal = estimate(item, rub, pool, {})
    if not deal:
        return {"why": "few", "prices": sorted(round(p) for x, p in (pool if near is None else near) if x.uid != item.uid)[:5]}
    if rub < deal["sell_rub"] * STUB:
        return {"why": "stub"}
    good = deal["profit_rub"] > 0 and deal["margin"] >= MIN_MARGIN
    return {"why": "ok" if good else "dear", "sell_rub": deal["sell_rub"]}


def find(items: Items, econ: dict[str, Any], market: Iterable[tuple[Listing, float]] | None = None) -> list[tuple[Listing, dict[str, Any]]]:
    """Объявления, которые есть смысл купить и продать дороже. Ненадёжные оценки идут последними."""
    pool = sound(items if market is None else market)
    out = []
    for item, rub in items:
        deal = estimate(item, rub, pool, econ)
        if deal and deal["profit_rub"] > 0 and deal["margin"] >= MIN_MARGIN:
            out.append((item, deal))
    out.sort(key=lambda x: (x[1]["trust"] == "low", -x[1]["profit_rub"]))
    return out[:SHOW]
