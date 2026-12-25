"""Маршруты доставки: пользователь сам задаёт, кто, куда и почём возит."""
from __future__ import annotations

from typing import Any

from . import auto
from .econ import Deal, average, evaluate
from .fx import Fx
from .sources import REGISTRY

DEFAULT_WEIGHT = 0.5  # кг, если вес не указан
LEGACY = {"RU": "olx2avito", "UZ": "avito2olx"}  # чью пошлину из econ.duty брать без маршрута


def _fits(place: str, source: str) -> bool:
    """Точка маршрута: ключ площадки, код страны или * (любая)."""
    return place in ("*", source, REGISTRY[source].country)


def matching(routes: list[dict[str, Any]], buy: str, sell: str) -> list[dict[str, Any]]:
    return [r for r in routes or [] if r.get("enabled", True)
            and _fits(str(r.get("from")), buy) and _fits(str(r.get("to")), sell)]


def cost(route: dict[str, Any], buy_rub: float, fx: Fx, weight: float | None = None, guess: float | None = None) -> tuple[float, float]:
    """(доставка, пошлина) в рублях."""
    def rub(key: str, cur: str) -> float:
        value = float(route.get(key) or 0)
        if not value:
            return 0.0
        converted = fx.to_rub(value, cur)
        if converted is None:  # молча посчитать нулём значит завысить прибыль
            raise ValueError(f"нет курса {cur} для маршрута «{route.get('name')}»")
        return converted
    cur = str(route.get("currency") or "RUB")
    kg = weight or float(route.get("weight_kg") or 0) or guess or DEFAULT_WEIGHT
    shipping = max(rub("min", cur), rub("fixed", cur) + rub("per_kg", cur) * kg
                   + buy_rub * float(route.get("percent") or 0))
    limit = rub("duty_limit", str(route.get("duty_currency") or "EUR"))
    return shipping, max(0.0, buy_rub - limit) * float(route.get("duty_rate") or 0)


def best(buy_price: float | None, buy_cur: str, sell_price: float | None, sell_cur: str,
         buy: str, sell: str, fx: Fx, econ: dict[str, Any], routes: list[dict[str, Any]] | None = None,
         weight: float | None = None, guess: float | None = None) -> Deal | None:
    """guess: вес, прикинутый по виду товара, если свой не вписан.
    Сделка по самому выгодному маршруту. Без маршрута действуют доставка и пошлины из econ."""
    buy_rub = fx.to_rub(buy_price, buy_cur)
    deals = []
    for route in matching(routes or [], buy, sell) if buy_rub else []:
        try:
            shipping, duty = cost(route, buy_rub, fx, weight, guess)
        except ValueError:
            continue
        deal = evaluate(buy_price, buy_cur, sell_price, sell_cur, "", fx,
                        {**econ, "shipping_rub": shipping}, duty)
        if deal:
            deal.route = str(route.get("name") or "маршрут")
            deal.days = int(route.get("days") or 0)
            deals.append(deal)
    if deals:
        return max(deals, key=lambda d: d.profit_rub)
    home, target = REGISTRY[buy].country, REGISTRY[sell].country
    if average(econ, "shipping"):
        econ = {**econ, "shipping_rub": auto.shipping(home, target, fx, weight or guess) or 0}
    paid: float | None = None
    if average(econ, "duty"):
        paid = auto.duty(home, target, buy_rub or 0, fx) or 0.0
    elif econ.get("duty_pct") is not None:
        paid = (buy_rub or 0) * float(econ["duty_pct"])
    elif auto.one_market(home, target):
        paid = 0.0  # внутри ЕАЭС и ЕС пошлины нет
    return evaluate(buy_price, buy_cur, sell_price, sell_cur, LEGACY.get(target, ""), fx, econ, paid)
