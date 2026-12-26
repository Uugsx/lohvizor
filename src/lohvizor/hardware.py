"""Детали компьютера: ищут «ssd 1tb», а в выдаче ноутбуки, где такой SSD стоит внутри.

Ноутбук дороже детали в разы: он попадал в результат, поднимал обычную цену, и настоящие SSD
отсеивались рядом с ним как слишком дешёвые.
"""
from __future__ import annotations

import re

_DRIVE = r"ssd|hdd|nvme|m\.2|накопител\w*|(?:ж[её]стк\w+|внешн\w+)\s+диск\w*|винчестер\w*|hard\s?(?:disk|drive)"
_CARD = r"видеокарт\w*|(?:rtx|gtx|rx)[\s-]?\d{3,4}(?:\s?(?:ti|super|xtx?))?|geforce|radeon"
_CHIP = r"процессор\w*|ryzen(?:\s\d)?|core\s+(?:i|ultra\s)\d|i[3579](?:-\s?\d{4,5}\w*)?|ultra\s[579]|r[3579]\s\d{4}\w*|xeon"
_MEMORY = r"оператив\w*|озу|ddr\d\w?|ram|sodimm|so-dimm"
_SCREEN = r"монитор\w*|монітор\w*|monitor\w*"
_STUDIO = re.compile(r"(?<!\w)(?:akg|k[127]\d\d|наушник\w*|headphones?)(?!\w)", re.I)
_KINDS = {name: re.compile(rf"(?<![\w.])(?:{words})(?!\w)", re.I)
          for name, words in (("drive", _DRIVE), ("card", _CARD), ("chip", _CHIP), ("memory", _MEMORY), ("screen", _SCREEN))}
# «RTX 4060 8GB DDR6» и «Ryzen 5 + DDR4» это ещё не компьютер
_ALIEN = {"drive": {"card", "chip", "memory"}, "card": {"chip", "drive"}, "chip": {"card", "drive"}, "memory": {"card", "chip"}, "screen": {"chip", "memory"}}
_MACHINE = re.compile(
    r"(?<!\w)(?:но[уо]тбук\w*|noutbuk\w*|notebook\w*|laptop\w*|ultra\s?book\w*|нетбук\w*|macbook\w*|imac|mac\s?(?:mini|studio)|моноблок\w*|monoblok\w*"
    r"|системн\w+\s+блок\w*|системник\w*|збірк\w*|компь?ютер[аы]?|комп['’ʼ`]?ютер[аи]?|kompyuter\w*|komputer\w*|computer|сервер\w*|server|пк|pc|сборк[аи]|sborka"
    r"|xbox|play\s?station|ps[345]|steam\s?deck|nintendo|планшет\w*|galaxy\s?book"
    r"|ideapad|thinkpad|vivobook|zenbook|legion|probook|elitebook|latitude|inspiron|vostro|optiplex|victus|pavilion|expertbook|zephyrus|cyborg|katana|omen\s\d\d"
    r"|tuf\s(?:gaming\s)?[af]\d\d|predator\s(?:helios|neo|triton)|nitro\s?(?:v\s?)?\d\d?|g1[4-8]|g[67]1[4-8]\w+)(?!\w)|\d{2}[.,]\d\s?[\"″”']|(?<!\w)1[4-8]\.\d\s?fhd", re.I)
# «SSD для ноутбука и ПК», «noutbuk uchun SSD»: вещь к компьютеру, а не он сам
_MEANT = re.compile(r"(?<!\w)(?:для|под|for|für|pour|para|per|pentru|do|на|из|от|с|from)\s+(?:[\w.+-]+[\s,/&]*){1,6}|(?:[\w-]+\s+){1,2}uchun(?!\w)", re.I)
_KIND_OF = re.compile(r"(?<!\w)(?:laptop|notebook|desktop|pc|server|ноутбучн\w+|серверн\w+)\s+(?=(?:ram|memory|memóri\w*|ssd|hdd|ddr\d|память|озу|cpu|gpu)(?!\w))", re.I)  # «laptop RAM»: память, а не ноутбук
_SAME_DRIVE = re.compile(r"(?<!\w)(?:nvme|m\.2|твердотельн\w*)(?!\w)", re.I)
# NVMe часто не называют: пишут «M.2 Gen4», «PCIe» или модель, у которой другого разъёма нет
_FAST = re.compile(r"(?<![\w.])(?:m\.?2|pci-?e|gen\s?[345](?:\.0)?(?:x4)?|9[6-9]0\s?(?:pro|evo)|9100\s?pro|sn\d{3,4}x?|nv[123])(?!\w)", re.I)
_SLOW = re.compile(r"(?<!\w)(?:sata|hdd|2[.,]5)(?!\w)", re.I)
_SIZE = re.compile(r"(?<![\d.,])(\d{1,4})\s?(гб|gb|тб|tb)(?!\w)", re.I)
_THOUSAND = re.compile(r"(?<!\w)(\d)(?:000|024|048|096)\s?(?:гб|gb)(?!\w)", re.I)


def asked(query: str) -> str:
    """Какую деталь ищут: drive, card, chip, memory или screen (монитор). Пусто, если ищут не деталь или сам компьютер с ней."""
    if _MACHINE.search(query):
        return ""
    kinds = [name for name, rx in _KINDS.items() if rx.search(query)]
    return kinds[0] if len(kinds) == 1 else ""


def inside(title: str, query: str) -> bool:
    """Продают компьютер, приставку или сервер, а деталь из запроса стоит у него внутри."""
    kind = asked(query)
    if not kind:
        return False
    if kind == "screen" and _STUDIO.search(title):
        return True  # AKG K240 Monitor это наушники
    rest = plain(title)
    # чужая начинка рядом («Core i5 / RTX 4060», «DDR4 8 ГБ / SSD») бывает только у целого компьютера
    others = {name for name, rx in _KINDS.items() if name not in (kind, "screen") and rx.search(rest)}
    if len(others) > 1 or others & _ALIEN[kind]:
        return True
    machine, part = _MACHINE.search(rest), _KINDS[kind].search(rest)
    return bool(machine and (not part or machine.start() < part.start()))


def _sizes(text: str) -> set[int]:
    text = _THOUSAND.sub(lambda m: f"{m[1]}tb", text)
    return {int(m[1]) * (1000 if m[2].lower() in ("tb", "тб") else 1) for m in _SIZE.finditer(text)}


def plain(title: str) -> str:
    """Название без «для игрового ПК»: к чему вещь подходит, а не что продают."""
    return _MEANT.sub(" ", _KIND_OF.sub("", title))


_KIT = re.compile(r"(?<!\d)([1248])\s?[xх×*]\s?(\d{1,3})(?!\d)", re.I)


def other_size(title: str, query: str) -> bool:
    """Ищут память на 32 ГБ, а это 96 ГБ или одна планка на 16 («2x16GB» это как раз 32)."""
    want = _sizes(query)
    if asked(query) != "memory" or len(want) != 1:
        return False
    named = _sizes(_KIT.sub(" ", title))
    kits = {int(m[1]) * int(m[2]) for m in _KIT.finditer(title)}
    return bool(named | kits) and not want & (named | kits)


def exact(title: str, query: str) -> bool:
    """Ровно тот накопитель: один объём, и он тот самый. «128GB / 256GB / 1TB» по цене младшего сюда не подходит."""
    want = _sizes(query)
    return asked(query) == "drive" and len(want) == 1 and _sizes(title) == want


def respell(title: str, query: str) -> str:
    """«Kingston NV3 NVMe 1TB», «Твердотельный накопитель 1000 ГБ»: тот же SSD на 1 ТБ, только слова другие."""
    if asked(query) != "drive":
        return title
    title = _THOUSAND.sub(lambda m: f"{m[1]}tb", title)
    if re.search(r"(?<!\w)ssd(?!\w)", query, re.I) and not re.search(r"(?<!\w)ssd", title, re.I) and _SAME_DRIVE.search(title):
        title = f"SSD {title}"
    if re.search(r"(?<!\w)nvme(?!\w)", query, re.I) and not re.search(r"nvme", title, re.I) and _FAST.search(title) and not _SLOW.search(title):
        title = f"NVMe {title}"
    return title
