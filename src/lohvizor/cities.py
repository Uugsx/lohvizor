"""Фильтр по городу: общий для поиска на странице и подписок бота."""
from __future__ import annotations

import unicodedata

from .models import Listing
from .sources import REGISTRY, avito, olx

CITIES = {"olx": olx.CITIES, "avito": avito.CITIES}  # где город умеет искать сама площадка
ENGLISH = {
    "tashkent": "ташкент", "samarkand": "самарканд", "bukhara": "бухара", "andijan": "андижан",
    "fergana": "фергана", "kokand": "коканд", "jizzakh": "джизак", "namangan": "наманган", "navoi": "навои",
    "qarshi": "карши", "termez": "термез", "guliston": "гулистан", "nukus": "нукус", "urgench": "ургенч",
    "moscow": "москва", "saint petersburg": "санкт-петербург", "st petersburg": "санкт-петербург",
    # по-узбекски латиницей: так город часто пишут сами жители
    "toshkent": "ташкент", "samarqand": "самарканд", "buxoro": "бухара", "andijon": "андижан",
    "farg'ona": "фергана", "farg‘ona": "фергана", "fargona": "фергана", "qo'qon": "коканд", "qo‘qon": "коканд",
    "qoqon": "коканд", "jizzax": "джизак", "navoiy": "навои", "termiz": "термез", "urganch": "ургенч",
    "питер": "санкт-петербург", "мск": "москва",
}
_LATIN = dict(zip("абвгдезийклмнопрстуфхцыэ", "abvgdeziiklmnoprstufhcye", strict=True)) | {
    "ж": "zh", "ч": "ch", "ш": "sh", "щ": "sch", "ю": "yu", "я": "ya", "ь": "", "ъ": "", "ё": "e"}


# один город на разных языках: площадка пишет «Київ» или «Warszawa», а ищут «Киев» и «Варшава»
SAME = [{"киев", "київ", "kyiv", "kiev"}, {"харьков", "харків", "kharkiv"}, {"одесса", "одеса", "odesa", "odessa"},
        {"львов", "львів", "lviv"}, {"днепр", "дніпро", "dnipro"}, {"варшава", "warszawa", "warsaw"},
        {"краков", "krakow", "kraków"}, {"вроцлав", "wroclaw", "wrocław"}, {"гданьск", "gdansk", "gdańsk"},
        {"прага", "praha", "prague"}, {"бухарест", "bucuresti", "bucurești", "bucharest"},
        {"будапешт", "budapest"}, {"вена", "wien", "vienna"}, {"мюнхен", "munchen", "münchen", "munich"},
        {"кёльн", "кельн", "koln", "köln", "cologne"}, {"тбилиси", "tbilisi", "თბილისი"},
        {"ереван", "yerevan", "երևան"}, {"кишинёв", "кишинев", "chisinau", "chișinău"},
        {"алматы", "алма-ата", "almaty"}, {"астана", "astana", "нур-султан"},
        {"шымкент", "shymkent"}, {"караганда", "қарағанды", "karaganda"}, {"бишкек", "bishkek"}]
# чей это город: «Алматы» не должен опустошать Avito, как и «Ташкент»
_LANDS = ["UA"] * 5 + ["PL"] * 4 + ["CZ", "RO", "HU", "AT", "DE", "DE", "GE", "AM", "MD"] + ["KZ"] * 4 + ["KG"]
_LAND = {n: land for names, land in zip(SAME, _LANDS, strict=True) for n in names}
_SAME = {_n: g for g in SAME for _n in g}


def split_words(text: str) -> list[str]:
    return [w.strip() for w in (text or "").split(",") if w.strip()]


def _plain(text: str) -> str:
    """Без регистра и надстрочных знаков: «Malmö» и «malmo» одно и то же."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def cities_for(city: str, source: str) -> list[str]:
    """Города для площадки: «Ташкент» не должен резать выдачу Avito."""
    own = CITIES.get(source, {})
    other = {c for key, names in CITIES.items() if key != source for c in names} - set(own)
    wanted = (ENGLISH.get(x.lower(), x.lower()) for x in split_words(city))
    return [c for c in wanted if c not in other and _LAND.get(c, REGISTRY[source].country) == REGISTRY[source].country]


def known_city(word: str) -> bool:
    """Город соседней страны, которого нет в списках OLX.uz и Avito. «Днепр» ещё и мотоцикл, его не берём."""
    return word.lower() in _SAME and word.lower() != "днепр"


def city_id(city: str, source: str) -> int | None:
    names = cities_for(city, source)
    return CITIES.get(source, {}).get(names[0]) if len(names) == 1 else None


def latin(city: str) -> str:
    """Один город латиницей для сайтов, которые ищут по нему сами. Пусто, если городов несколько."""
    names = split_words(city)
    return _to_latin(names[0]) if len(names) == 1 else ""


def _to_latin(text: str) -> str:
    return "".join(_LATIN.get(c, c) for c in text.lower())


def filters(city: str, source: str) -> bool:
    """Площадка сообщает город, и он относится к ней."""
    return bool(REGISTRY[source].city and cities_for(city, source))


def fits(city: str, item: Listing) -> bool:
    """Подходит ли объявление. Чего площадка не сообщает, то не отбрасываем."""
    if not filters(city, item.source) or city_id(city, item.source) is not None:
        return True  # во втором случае уже отфильтровала площадка
    place = _plain(f"{item.city} {item.region}")
    place_latin = _to_latin(place)  # «Almaty» находит «Алматы»: сравниваем и латиницей
    names = {n for name in cities_for(city, item.source) for n in _SAME.get(name, {name})}
    return any(_plain(name) in place or latin(name) in place or latin(name) in place_latin for name in names)
