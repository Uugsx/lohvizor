"""Версия внутри одной модели: PS5 Digital, Quest 3S, Pixel 7a, MacBook Air 15.

Название почти одно, а цена другая: без этого дешёвая версия выглядит выгодной сделкой.
`marks`: признаки, без которых это обычная версия («PS5» это с дисководом). `facts`: то, что продавец
может просто не написать (память, размер часов), поэтому спорят они, только если названы у обоих.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .normalize import is_car, norm_text, specs

_MARKS = [(mark, re.compile(rx)) for mark, rx in (
    ("digital", r"(?=.*\bplaystation [45]\b)(?=.*\b(?:digital|диджитал|цифров\w+|dis[ck]less|dis[ck]siz|без (?:дисковод\w*|привод\w*|диска?))\b(?! (?:игр|gam)))"),
    ("a", r"\bpixel \d{1,2} ?a\b"),
    ("3s", r"\bquest 3 ?s\b"),
    ("se", r"\bmini [23] se\b"),
    ("pro", r"\b(?:dji|mavic)\b.*\bmini \d pro\b"),
    ("4k", r"\b(?:dji|mavic)\b.*\bmini 4 ?k\b"),
    ("mini", r"\b(?:gopro|hero) ?(?:hero ?)?\d{1,2}(?: black)? mini\b"),
    ("fe", r"\btab s\d{1,2} ?fe\b"),
    ("plus", r"\btab [as]\d{1,2}(?: fe)? plus\b"),
    ("ultra", r"\btab s\d{1,2} ultra\b"),
    ("lite", r"\btab [as]\d{1,2} lite\b"),
    ("oled", r"(?=.*\bswitch\b)(?=.*\boled\b)"),
    ("ones", r"\bxbox one s\b"), ("onex", r"\bxbox one x\b"),
    ("seriess", r"\bxbox series s\b"), ("seriesx", r"\bxbox series x\b"),
    # чип M3 Pro дороже обычного M3. У 13 дюймов такого чипа нет: «MacBook M1 Pro 13» это MacBook Pro
    ("chippro", r"\bmacbook\b(?!.*\b13\b).*\bm[1-5] pro\b"),
    ("chipmax", r"\bmacbook\b.*\bm[1-5] max\b"),
    ("15in", r"\bmacbook\b.*\b15\b(?! (?:цикл|cycl|ядер|дн|мин|час))"),
    ("classic", r"\bsamsung watch \d\b.*\bclassic\b"),
    ("cellular", r"\bipad\b.*\b(?:cellular|lte|[45]g|sim|сим)\b"),
)]
_AIR = re.compile(r"\bmacbook\b.*\bair\b|\bair\b.*\bmacbook\b")
NAMES = frozenset(mark for mark, _ in _MARKS)
# Xbox в поиске разбирает compare: по запросу «xbox one» человек ждёт и S, и X
_LOOSE = {"ones", "onex", "seriess", "seriesx", "cellular"}
_FAMILY = re.compile(r"\b(?:playstation|pixel|quest|dji|mavic|gopro|hero|tab|switch|macbook|samsung watch)\b")

_WATCH = re.compile(r"\bwatch\b.*?(?<!\d)(38|4[0-24-69])(?: ?(?:mm|мм))?(?![\w%])")
_PRO_INCH = re.compile(r"\b(13|14|16)\b(?! (?:256|512|1t|2t|гб|цикл|ядер))")
_MEMORY = re.compile(r"(?<![\d.])(64|128|256|512|1024)(?!\d)(?!\s*(?:тыс|т\.|км|km|ming|минг|%|проц|м2|м²|m2|кв|цикл|cycl|мм|mm|см|cm|вт|w(?!\w)|гц|hz|[$€₽₸]|сум|руб|сот|кг|kg))", re.I)
_PERCENT = re.compile(r"\d+\s*(?:%|процент\w*|foiz)", re.I)  # «батарея 15%» это не 15 дюймов
_NOT_MEMORY = re.compile(r"пробег|probeg|квартир|kvartir|комнат|xonali|участок|(?<!\w)дом(?!\w)", re.I)
RAM = {"12g", "18g", "24g", "36g", "48g"}  # столько бывает только оперативки
ENOUGH = 3  # меньше объявлений: это ещё не цена


def _size(mem: str) -> int:
    return int(mem[:-1]) * {"m": 1, "g": 1000, "t": 1_000_000}[mem[-1]]


@lru_cache(maxsize=20000)
def memory(title: str) -> str:
    """Память из названия: «128GB», «128 гб» и просто «iPhone 13 128». Из «12GB 256GB» берём накопитель, а не оперативку."""
    found = [s[4:] for s in specs(title) if s.startswith("mem:")]
    best = max(found, key=_size, default="")
    ram = best in RAM or (best in {"8g", "16g", "32g"} and "macbook" in norm_text(title))
    if best and not ram and (best[-1] != "g" or _size(best) >= 32_000):
        return "1t" if best == "1024g" else best
    if not best and (is_car(title) or _NOT_MEMORY.search(title)):
        return ""  # у машины 128 это пробег, у квартиры площадь
    bare = _MEMORY.search(re.sub(r"\d+\s*(?:gb|гб)\b", " ", title.lower()) if best else title)
    if bare:
        return "1t" if bare[1] == "1024" else f"{bare[1]}g"
    return "" if ram else best


@lru_cache(maxsize=20000)
def marks(title: str) -> frozenset[str]:
    norm = norm_text(_PERCENT.sub(" ", title))
    if not _FAMILY.search(norm) and "xbox" not in norm and "ipad" not in norm:
        return frozenset()
    found = {mark for mark, rx in _MARKS if rx.search(norm)}
    if "15in" in found and not _AIR.search(norm):
        found.discard("15in")
    return frozenset(found)


@lru_cache(maxsize=20000)
def facts(title: str) -> dict[str, str]:
    norm, out = norm_text(_PERCENT.sub(" ", title)), {}
    if watch := _WATCH.search(norm):
        out["watch"] = f"{watch[1]}mm"
    if "macbook" in norm and "pro" in norm.split() and "air" not in norm.split():
        sizes = _PRO_INCH.findall(norm)
        if sizes:
            out["inch"] = f"{min(sizes)}in"
    return out


def tags(title: str) -> set[str]:
    """Всё, что отличает версию: идёт в ключ товара."""
    return {*marks(title), *facts(title).values()}


def differs(a: dict[str, str], b: dict[str, str]) -> bool:
    return any(a[k] != b[k] for k in a.keys() & b.keys())


def clash(a: str, b: str) -> bool:
    """Одна модель, но разные версии, память или год: сравнивать цены нельзя."""
    if marks(a) != marks(b) or differs(facts(a), facts(b)):
        return True
    one, two = memory(a), memory(b)
    if one and two and one != two:
        return True
    if not (is_car(a) and is_car(b)):
        return False
    from .compare import car_year  # он сам опирается на этот модуль
    years = car_year(a), car_year(b)
    return bool(all(years) and abs(years[0] - years[1]) > 1)


def alike(a: str, b: str) -> bool:
    """Версия та же, цены можно сравнивать."""
    return marks(a) == marks(b) and not differs(facts(a), facts(b))


_CONSOLE = re.compile(r"\b(?:playstation \d|switch)\b")
_EXACT = re.compile(r"\b(?:slim|слим|fat|фат)\b")


def foreign(title: str, query: str) -> bool:
    """В объявлении не та версия, что в запросе: «Quest 3S» по запросу «quest 3».

    Просто «ps5» и «nintendo switch» это вся линейка: Digital и OLED показываем, но в обычную цену не берём (`priced`)."""
    norm = norm_text(query)
    if not _FAMILY.search(norm) or (_CONSOLE.search(norm) and not marks(query) and not _EXACT.search(norm)):
        return False
    return marks(title) - _LOOSE != marks(query) - _LOOSE or differs(facts(title), facts(query))


def priced(titles: list[str], query: str) -> list[bool]:
    """По каким объявлениям считать обычную цену: по версии из запроса, если таких хватает."""
    if not _FAMILY.search(norm_text(query)):
        return [True] * len(titles)
    own = [marks(t) - _LOOSE == marks(query) - _LOOSE for t in titles]
    return own if sum(own) >= ENOUGH else [True] * len(titles)
