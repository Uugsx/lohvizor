"""Модель любого товара по названию: «RTX 3060 Ti», «Logitech K380», «i5-12400F», «Hyperx Pulsefire Saga».

`match.generation` знает телефоны, приставки и Dyson. Здесь правило общее: в названии ищется артикул, а если его
нет, латинские слова марки и серии. Точность ниже, поэтому такие группы сравниваются по нижним ценам.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import editions, match
from .normalize import one_script

Key = tuple[str, ...]

_CHIP = re.compile(r"\b(rtx|gtx|rx|gt|quadro|arc|ryzen\s?[3579]|r[3579]|core\s?i[3579]|i[3579]|ultra\s?[579]|xeon)[\s-]*(?:pro\s+)?"
                   r"([a-z]?\d{3,5}[a-z]{0,2}\d?[a-z]?)(?:\s*(ti\s?super|ti|super|xtx|xt|gre)\b)?")
_CODE = re.compile(r"(?<![\w-])(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]*\d)[a-z0-9][a-z0-9-]{1,}[a-z0-9](?![\w-])")
_UNIT = re.compile(r"\d+(?:[.,]\d+)?-?(?:gb|tb|mb|hz|ghz|mhz|w|kw|v|a|ah|mah|mm|cm|m|kg|gr?|ml|l|k|x|p|bit|mp|in|inch|port|pin|dpi|fps|sm|shi|chi|ta|yil|oy|kun|x\d+)"
                   r"|ddr\d\w?|usb\d?|usb-c|type-?c|wi-?fi\d?|[345]g|[248]k|m2|ip\d\d|sata\d?|pci-?e?\d?|h\d{2}|full-?hd|hdmi\d?")
_SIZE = re.compile(r"\b(\d{1,4})\s?(gb|tb|гб|тб)(?![a-zа-я])")
_STORAGE = re.compile(r"\b(?:ssd|hdd|nvme|ram|ddr\d|озу|оператив\w*|накопител\w*|флеш\w*|жестк\w*|жёстк\w*|memory|micro\s?sd)", re.I)
_DISK = re.compile(r"\b(?:ssd|hdd|nvme)\b", re.I)
_WHOLE = re.compile(r"\b(?:пк|pc|компьютер\w*|kompyuter\w*|komputer\w*|ноутбук\w*|noutbuk\w*|notebook|laptop|системн\w+|сборк\w+|моноблок\w*|imac)\b")
_WORD = re.compile(r"[a-z]{2,}|\d{1,4}(?![\w.,-]*\s?(?:gb|tb|hz|w|v|mah|mm|cm|kg|ml|гб|тб|гц|вт|в|а|мм|см|кг|мл|шт|dona|ming|mln|год|мес)\b)(?!\d)")
_PLAIN = {"original", "new", "novyy", "noviy", "yangi", "ideal", "holati", "holat", "zor", "yaxshi", "sotiladi", "sotaman", "bor", "yoq", "uchun", "narxi", "arzon", "super", "top", "premium", "quality", "full", "set", "box", "gaming", "game", "wireless", "bluetooth", "mouse", "keyboard", "klaviatura", "sichqoncha", "monitor", "videokarta", "naushnik", "quloqchin", "charger", "usb", "type", "hd", "led", "lcd", "rgb", "gb", "tb", "hz", "the", "and", "for", "with", "from", "sale", "black", "white", "red", "blue", "green", "pink", "gray", "grey", "silver", "gold", "color", "dostavka", "kafolat", "garantiya", "optom", "dona", "ta", "va", "bilan", "ishlaydi", "kompyuter", "simsiz", "by", "noutbuk", "laptop", "notebook", "pc", "ssd", "hdd", "ram", "ddr", "nvme", "wifi"}

_LINE = {"mini", "pro", "max", "plus", "lite", "ultra", "tkl", "slim", "bt"}

# Другое устройство той же семьи: Portal это не консоль, на запрос «playstation 5»
# он иначе считается тем же товаром и тянет цену консоли к своей.
_ALONE: dict[str, tuple[str, ...]] = {"playstation": ("portal",)}


@lru_cache(maxsize=20000)
def chips(title: str) -> frozenset[str]:
    """Видеокарты в названии: «rtx 4070», «rtx 4070 ti» и «rtx 4070 super» это три разные."""
    low = re.sub(r"[^\w\s-]", " ", one_script(title.lower()))
    return frozenset(" ".join([m[1], *re.sub(r"(?<=\d)(ti|super|xtx|xt)$", r" \1", m[2]).split(), *(m[3] or "").split()])
                     for m in _CHIP.finditer(low) if m[1] in ("rtx", "gtx", "rx"))


def whole(title: str) -> bool:
    """Компьютер целиком, а не деталь."""
    return bool(_WHOLE.search(title.lower()))


@lru_cache(maxsize=20000)
def key(title: str) -> Key:
    """Одинаковый ключ значит один и тот же товар. Пусто, если модель не разобрать."""
    known = match.generation(title)
    low = " ".join(re.sub(r"[^\w\s.,+-]", " ", one_script(title.lower())).split())
    if known and not _DISK.search(title):  # «SSD Samsung 990» это не Galaxy
        family, _, model = known.partition(":")
        aside = next((w for w in _ALONE.get(family, ()) if re.search(rf"\b{w}\b", low)), "")
        return (f"{family}-{aside}:{model}" if aside else known, *sorted(match.variant(title) | editions.tags(title)))
    parts = {" ".join([re.sub(r"\s+|^core", "", m[1]), *re.sub(r"(?<=\d)(ti|super|xtx|xt)$", r" \1", m[2]).split(), *(m[3] or "").split()])
             for m in _CHIP.finditer(low)}
    rest = _CHIP.sub(" ", low)
    # «K 361 BT», «K361-BT» и «k361bt» это одна модель
    rest = re.sub(r"(?<![\w-])([a-z]) (?=\d{2,4}(?!\d))", r"\1", rest)
    rest = re.sub(r"(?<=\d)[\s-]?bt\b", " bt", rest)
    parts |= {m[0].replace("-", "") for m in _CODE.finditer(rest) if not _UNIT.fullmatch(m[0])}
    if not parts:
        words = [w for w in _WORD.findall(rest) if w not in _PLAIN and w not in _LINE]
        letters = [w for w in words if not w.isdigit()]
        if letters[:1] == ["airpods"] and (kind := {"pro", "max"} & set(rest.split())):
            return (f"airpods {min(kind)}",)  # поколение не назвали, но это не обычные AirPods
        if len(words) < 2 or not letters or len(letters[0]) < 3:
            return ()
        parts = {" ".join(words[:4])}
    parts |= _LINE & set(rest.split())  # MX Keys и MX Keys Mini стоят по-разному
    parts |= editions.tags(title)
    if _STORAGE.search(low):
        parts |= {m[1] + {"гб": "gb", "тб": "tb"}.get(m[2], m[2]) for m in _SIZE.finditer(low)}
    if _WHOLE.search(low):
        parts.add("pc")  # компьютер с RTX 3060 и сама видеокарта это разные товары
    return tuple(sorted(parts))


def squash(title: str) -> str:
    """Название для поиска частей ключа: «RTX-3060Ti» и «rtx 3060 ti» выглядят одинаково."""
    return re.sub(r"[^a-z0-9а-яё]", "", one_script(title.lower()))


def same(title: str, flat: str, wanted: Key) -> bool:
    """Тот же товар: ключ совпал или все его части есть в названии. flat: squash(title), чтобы не считать дважды."""
    mine = key(title)
    if mine == wanted:
        return True
    if editions.marks(title) != editions.NAMES & set(wanted) - (_LINE - editions.marks(title)):
        return False  # Quest 3 и 3S, Xbox One S и X
    whole = _LINE | {"pc"}
    codes = [[p for p in k if " " not in p and p not in whole] for k in (mine, wanted)]
    if len(codes[0]) == len(codes[1]) == 1 and whole & set(wanted) == whole & set(mine):
        long, short = sorted((codes[0][0], codes[1][0]), key=len, reverse=True)
        if len(short) >= 5 and long.endswith(short) and len(long) - len(short) <= 3:
            return True  # «EO-IG955» и «IG955»
    if ":" in wanted[0] or (mine and ":" in mine[0]) or whole & set(wanted) != whole & set(mine):
        return False
    # лишний артикул в названии это уже комплект или другой товар
    extra = [p for p in mine if p not in wanted and p not in whole and (" " not in p or _CHIP.fullmatch(p))
             and (_CHIP.fullmatch(p) or squash(p) not in squash(" ".join(wanted)))]
    return not extra and all(squash(w) in flat for part in wanted if part != "pc" and part not in editions.NAMES for w in part.split())


SHORT_CODE = 4


def words(title: str) -> str:
    """Чем искать такой же товар на площадке."""
    found = key(title)
    if not found or ":" in found[0]:
        return match.model_query(title) if found else ""
    if len(found) == 1 and re.search(r"\d", found[0]):
        return _as_written(title, found[0])
    tail = {"ones": "s", "onex": "x", "seriess": "s", "seriesx": "x"}  # «xbox one» + «ones»: ищем «xbox one s»
    return " ".join(sorted((tail.get(p, p) for p in found if p != "pc"), key=lambda p: p in tail.values()))


def _as_written(title: str, code: str) -> str:
    """Артикул так, как его пишут люди: «eoig955» площадка не находит, «eo-ig955» находит.
    Короткому нужна марка: по «k44» приходит что угодно, по «akg k44» наушники."""
    low = one_script(title).lower()
    m = re.search(r"[\s./-]?".join(map(re.escape, code)), low)
    if not m:
        return code
    brand = re.findall(r"\b[a-z]{2,}\b", low[:m.start()])
    return " ".join([*brand[-1:], m[0]]) if len(code) <= SHORT_CODE else m[0]
