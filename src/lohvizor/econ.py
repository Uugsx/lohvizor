from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import auto
from .fx import Fx


@dataclass
class Deal:
    buy_rub: float
    sell_rub: float
    duty_rub: float
    shipping_rub: float
    fees_rub: float
    reserve_rub: float
    profit_rub: float
    margin: float
    route: str = ""
    days: int = 0

    def as_dict(self) -> dict[str, float]:
        return self.__dict__.copy()


COSTS = ("shipping", "duty", "fees", "reserve")


def counted(econ: dict[str, Any], default: tuple[str, ...] = COSTS) -> tuple[str, ...]:
    """Какие расходы вычитать. Пользователь выбирает их галочками на странице, хранится в econ.count."""
    chosen = econ.get("count")
    return tuple(c for c in COSTS if c in chosen) if isinstance(chosen, list) else default


def average(econ: dict[str, Any], name: str) -> bool:
    """Брать ли среднее вместо своей цифры: пустое поле на странице."""
    return name in (econ.get("auto") or ())


def rates(econ: dict[str, Any]) -> tuple[float, float]:
    """(размещение, запас на торг) долей от цены продажи."""
    return (auto.FEES if average(econ, "fees") else float(econ.get("fees_pct") or 0),
            auto.RESERVE if average(econ, "reserve") else float(econ.get("reserve_pct") or 0))


def evaluate(buy_price: float | None, buy_cur: str, sell_price: float | None,
             sell_cur: str, direction: str, fx: Fx, econ: dict[str, Any],
             duty_rub: float | None = None) -> Deal | None:
    buy_rub = fx.to_rub(buy_price, buy_cur)
    sell_rub = fx.to_rub(sell_price, sell_cur)
    if not buy_rub or not sell_rub:
        return None

    rate = fx.rates()
    # EUR и USD к рублю через UZS
    rub_per_eur = rate["uzs_per_eur"] / rate["uzs_per_rub"]
    rub_per_usd = rate["uzs_per_usd"] / rate["uzs_per_rub"]

    duty = econ.get("duty") or {}
    if duty_rub is not None:      # посчитана по маршруту пользователя
        pass
    elif direction == "olx2avito":  # ввоз в РФ
        d = duty.get("rf") or {}
        limit_rub = float(d.get("free_limit_eur") or 0) * rub_per_eur
        duty_rub = max(0.0, buy_rub - limit_rub) * float(d.get("rate") or 0)
    elif direction == "avito2olx":  # ввоз в УЗ
        d = duty.get("uz") or {}
        limit_rub = float(d.get("free_limit_usd") or 0) * rub_per_usd
        duty_rub = max(0.0, buy_rub - limit_rub) * float(d.get("rate") or 0)
    else:                          # другая страна: пошлину задаёт маршрут
        duty_rub = 0.0

    shipping = float(econ.get("shipping_rub") or 0)
    fees_pct, reserve_pct = rates(econ)
    fees, reserve = sell_rub * fees_pct, sell_rub * reserve_pct
    use = counted(econ)
    duty_rub, shipping, fees, reserve = (cost if name in use else 0.0 for name, cost in (
        ("duty", duty_rub), ("shipping", shipping), ("fees", fees), ("reserve", reserve)))
    profit = sell_rub - buy_rub - duty_rub - shipping - fees - reserve
    return Deal(
        buy_rub=round(buy_rub, 2), sell_rub=round(sell_rub, 2),
        duty_rub=round(duty_rub, 2), shipping_rub=round(shipping, 2),
        fees_rub=round(fees, 2), reserve_rub=round(reserve, 2),
        profit_rub=round(profit, 2),
        margin=round(profit / buy_rub, 4) if buy_rub else 0.0,
    )


def passes(deal: Deal | None, econ: dict[str, Any]) -> bool:
    if deal is None:
        return False
    return (deal.profit_rub >= float(econ.get("min_profit_rub") or 0)
            and deal.margin >= float(econ.get("min_margin_pct") or 0))
