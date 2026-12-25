"""Средние расходы, когда своих цифр нет: доставка по зоне и весу, ввоз по правилам страны.

Это прикидка, а не тариф. Доставка по Европе и миру: прайс DHL Paket для частных лиц (2025).
Между странами СНГ единого прайса нет, там оценка программы. Ввоз: правила на 2026 год.
"""
from __future__ import annotations

import re

from .fx import Fx

FEES = 0.05     # продвижение объявления
RESERVE = 0.06  # торг и брак
WEIGHT = 0.5    # кг, если вес не указан и вещь не узнали
# вес с упаковкой по виду товара, прикидка. Первое совпадение побеждает
_HEAVY = tuple((re.compile(rf"(?<!\w)(?:{words})", re.I), kg) for words, kg in (
    (r"чехол|чехл|кабел|зарядк|стекл|пл[её]нк|диск\w*\s+(?:ps|пс|xbox)|игр[аы]\s|геймпад|джойстик|dual\s?sense|картридж|подписк|пульт|коробк|наклейк|ремеш|case(?!\w)", 0.5),
    (r"стиральн|холодильник|xolodilnik|muzlatgich|посудомо", 65), (r"диван|шкаф|кровать|divan", 60), (r"кондиционер|konditsioner|плит[аы]\s|электроплит", 40),
    (r"матрас|матрац", 20), (r"велосипед|velosiped|bicycle|bike(?!\w)", 18), (r"электросамокат|самокат", 16),
    (r"телевизор|televizor|smart\s?tv|qled|\d{2}\s?(?:дюйм|\")\w*\s+tv", 15), (r"коляск|микроволнов", 14),
    (r"системн\w+\s+блок|(?:игровой|gaming)\s+(?:пк|компьютер|pc)|компьютер|kompyuter", 10), (r"шин[аы]|резина|колеса|колёса", 10),
    (r"принтер|мфу", 8), (r"монитор|monitor", 6), (r"playstation|play\s?station|ps\s?[345](?!\d)|пс\s?[345](?!\d)|плейстей?шн|xbox|иксбокс", 5),
    (r"пылесос|vacuum|гитар|робот-пылесос", 5), (r"macbook|макбук|ноутбук|laptop|noutbuk|thinkpad|ideapad|vivobook", 3),
    (r"видеокарт|rtx\s?\d|gtx\s?\d|dyson|дайсон", 2.5), (r"кроссовк|ботинк|куртк|фотоаппарат|зеркалк", 1.5),
    (r"nintendo|нинтендо|steam\s?deck|ipad|айпад|планшет|planshet|galaxy\s+tab", 1.2)))

EAEU = {"RU", "KZ", "KG", "AM"}  # между собой без пошлины
CIS = EAEU | {"UZ", "TJ", "GE"}
EU = {"AT", "BE", "BG", "CZ", "DE", "DK", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "NL", "PL",
      "PT", "RO", "SE", "SI", "SK"}
EUROPE = EU | {"GB", "NO", "UA"}

# за посылку и за кг
ZONES = ((CIS, 1400, 800, "RUB"), (EU, 13, 0.7, "EUR"), (EUROPE, 21, 0.9, "EUR"))
FAR = (36, 7.8, "EUR")

VAT = {**dict.fromkeys(EU, 0.21), "GB": 0.20, "NO": 0.25}  # НДС на ввоз со всей цены

# своя посылка по стране, если покупатель не в городе продавца: почта и курьер, рубли
LOCAL = {"olx": 350.0, "avito": 400.0, "kufar": 250.0, "vinted": 600.0, "ebay": 1800.0}


def one_market(buy: str, sell: str) -> bool:
    """Страны без таможни между собой."""
    return buy == sell or {buy, sell} <= EAEU or {buy, sell} <= EU


# «Магнит на холодильник», «Шланг для стиральной машины»: вес не тот, что у самой вещи
_ADDON = re.compile(r"(?<!\w)(?:для|на|к|под|for|für|pour|do|uchun)\s+(?:\w+\s+){0,2}$", re.I)
_SMALL = re.compile(r"^\W*(?:магнит|шланг|насос|кронштейн|подставк|аккумулятор|батаре|насадк|фильтр|щ[её]тк|мешк|мешок|ножк|ручк|полк[аи]|уплотнител|тэн|ремень|блок\s+питания|плат[аы]|держател|сумк|накладк|клавиатур|матриц|экран\w*|диспле|шлейф)", re.I)
_BULKY = re.compile(r"стол|тумб|шкаф|стойк|кресл", re.I)


def weigh(title: str) -> float:
    """Сколько примерно весит посылка с такой вещью, кг."""
    found = next((m for rx, _ in _HEAVY if (m := rx.search(title or ""))), None)
    if found and not _BULKY.search(title[:found.start()]) and (_ADDON.search(title[:found.start()]) or _SMALL.match(title)):
        return WEIGHT
    return next((float(kg) for rx, kg in _HEAVY if rx.search(title or "")), WEIGHT)


def shipping(buy: str, sell: str, fx: Fx, weight: float | None = None) -> float | None:
    if buy == sell:
        return 0.0
    base, per_kg, cur = next((z[1:] for z in ZONES if {buy, sell} <= z[0]), FAR)
    return fx.to_rub(base + per_kg * (weight or WEIGHT), cur)


def local(source: str) -> float:
    """Средняя доставка по стране площадки. 0, если отправлять некуда."""
    return LOCAL.get(source, 0.0)


def duty(buy: str, sell: str, buy_rub: float, fx: Fx) -> float | None:
    """Пошлина и налог на ввоз. None: правил этой страны программа не знает."""
    if one_market(buy, sell):
        return 0.0
    if sell in EAEU:
        free, rate = fx.to_rub(200, "EUR"), 0.15
    elif sell == "UZ":
        free, rate = fx.to_rub(200, "USD"), 0.30
    elif sell in VAT:
        free, rate = 0.0, VAT[sell]
    else:
        return None
    return None if free is None else max(0.0, buy_rub - free) * rate
