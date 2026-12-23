"""Перепродажа у себя: за сколько уйдёт объявление на той же площадке и что останется."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from .analysis import median
from .econ import counted, rates
from .models import Listing
from .normalize import condition_kind, norm_text, specs

MIN_LIKE = 5      # меньше похожих: цену продажи не называем
MIN_MARGIN = 0.05  # прибыль в пару процентов съест первый же торг
DOUBT = 0.65      # дешевле 65% цены продажи: чаще поломка, залог или обман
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


def estimate(item: Listing, buy_rub: float, market: Items, econ: dict[str, Any]) -> dict[str, Any] | None:
    """Оценка по похожим объявлениям. None, если похожих мало."""
    like = [(x, rub) for x, rub in market
            if x.uid != item.uid and not (item.seller and x.seller == item.seller)]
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
    return {"buy_rub": round(buy_rub), "sell_rub": round(sell), "fees_rub": round(fees), "reserve_rub": round(reserve),
            "profit_rub": round(profit), "margin": round(profit / buy_rub, 4) if buy_rub else 0.0,
            "like": len(like), "scope": scope, "city": item.city if scope == "city" else "",
            "exact": exact, "doubtful": buy_rub < sell * DOUBT}


def find(items: Items, econ: dict[str, Any], market: Iterable[tuple[Listing, float]] | None = None) -> list[tuple[Listing, dict[str, Any]]]:
    """Объявления, которые есть смысл купить и продать дороже. Сомнительно дешёвые идут последними."""
    pool = list(market) if market is not None else items
    out = []
    for item, rub in items:
        deal = estimate(item, rub, pool, econ)
        if deal and deal["profit_rub"] > 0 and deal["margin"] >= MIN_MARGIN:
            out.append((item, deal))
    out.sort(key=lambda x: (x[1]["doubtful"], -x[1]["profit_rub"]))
    return out[:SHOW]
