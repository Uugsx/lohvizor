"""Фильтр по городу: общий для поиска на странице и подписок бота."""
from __future__ import annotations

import re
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
    "dushanbe": "душанбе", "khujand": "худжанд", "qoraqalpogiston": "каракалпакстан", "qoraqalpog'iston": "каракалпакстан", "каракалпакия": "каракалпакстан", "karakalpakstan": "каракалпакстан", "osh": "ош",
    "тошкент": "ташкент", "самарқанд": "самарканд", "бухоро": "бухара", "андижон": "андижан", "фарғона": "фергана", "қўқон": "коканд",
    "жиззах": "джизак", "навоий": "навои", "урганч": "ургенч", "қарши": "карши", "термиз": "термез",
    "питер": "санкт-петербург", "спб": "санкт-петербург", "мск": "москва", "петербург": "санкт-петербург", "ростов": "ростов-на-дону", "нижний": "нижний новгород",
    "алма-ата": "алматы", "нур-султан": "астана",
    # районы Ташкента: площадка знает только город целиком
    **dict.fromkeys(DISTRICTS := ("юнусабад", "чиланзар", "чилонзор", "chilonzor", "yunusobod", "яккасарай", "сергели", "sergeli", "шайхантахур",
                     "алмазар", "яшнабад", "мирабад", "учтепа", "бектемир", "мирзо-улугбек"), "ташкент"),
}
# города, которых площадка по номеру не знает: отбираем их в выдаче сами. Чьи они: OLX.uz не ищет Казань, Avito не ищет Чирчик
TOWNS = {
    "RU": "новосибирск екатеринбург казань нижний_новгород челябинск самара омск ростов-на-дону уфа красноярск воронеж пермь волгоград краснодар "
          "саратов тюмень тольятти ижевск барнаул ульяновск иркутск хабаровск ярославль владивосток махачкала томск оренбург кемерово новокузнецк "
          "рязань астрахань пенза липецк киров чебоксары тула калининград курск улан-удэ ставрополь сочи тверь магнитогорск иваново брянск "
          "белгород сургут нижний_тагил чита архангельск калуга смоленск курган череповец вологда псков мурманск саранск якутск грозный "
          "подольск мытищи балашиха химки люберцы набережные_челны йошкар-ола старый_оскол новороссийск симферополь севастополь",
    "UZ": "чирчик ангрен алмалык янгиюль бекабад маргилан шахрисабз денау каттакурган хива зарафшан чуст асака шахрихан кувасай паркент "
          "газалкент келес янгиер учкудук китаб ургут каракалпакстан",
    "KZ": "алматы астана шымкент караганда актобе тараз павлодар усть-каменогорск семей атырау костанай кызылорда уральск петропавловск актау "
          "темиртау туркестан кокшетау талдыкорган экибастуз рудный",
    "KG": "бишкек ош джалал-абад каракол токмок",
    "TJ": "душанбе худжанд бохтар куляб истаравшан",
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
_LAND |= {t.replace("_", " "): land for land, names in TOWNS.items() for t in names.split()}
_PLACE = re.compile(r"^(?:г\.?|гор\.|город|shahri|city)\s+|\s+(?:город|shahri|city)$")


def _flat(text: str) -> str:
    return re.sub(r"[-\s]+", " ", text.lower().replace("ё", "е")).strip(" .,")


def _forms(name: str) -> set[str]:
    """«ташкент» -> «ташкенте», «ташкенту»: так город пишут после «в» и «по»."""
    head, _, last = name.rpartition(" ")
    if not re.fullmatch(r"[а-я]{3,}", last):
        return {name}
    if last[-1] == "а":
        ends = {last[:-1] + e for e in ("е", "ы", "у", "и")}
    elif last[-1] in "ьй":
        ends = {last[:-1] + e for e in ("и", "е", "ю", "я")}
    elif last[-1] in "оиыуе":
        ends = set()
    else:
        ends = {last + e for e in "еуа"}
    return {name, *(f"{head} {e}".strip() for e in ends)}


_CASES = {"оше": "ош", "оша": "ош", "нижнем новгороде": "нижний новгород", "нижнего новгорода": "нижний новгород", "нижнему новгороду": "нижний новгород",
          "ростове на дону": "ростов-на-дону", "ростове": "ростов-на-дону", "алма ате": "алматы", "набережных челнах": "набережные челны"}


def _known() -> dict[str, str]:
    """Все написания известных городов: без дефисов и в падежах."""
    out: dict[str, str] = {}
    base = {*CITIES["olx"], "москва", "санкт-петербург", *_LAND}
    for name in base:
        for form in _forms(_flat(name)) if _LAND.get(name) in (None, *TOWNS) else {_flat(name)}:
            out.setdefault(form, name)
    for name, real in ENGLISH.items():
        for form in _forms(_flat(name)):
            out[form] = real
        if real in CITIES["olx"]:  # «toshkentda», «Тошкентдан»: в городе и из города
            for end in ("da", "dan", "ga", "да", "дан", "га"):
                if end.isascii() == name.isascii():
                    out[_flat(name) + end] = real
    return out | _CASES


_KNOWN = _known()  # их узнаём и в конце запроса. Все 3600 городов Avito там путались бы с обычными словами
_AVITO = {_flat(name): name for name in CITIES["avito"]}
_SKIP = {"днепр", "нижний", "спб", "рудный", "китаб", "чуст", "семей"} - {"спб"}  # в конце запроса это чаще не город


def canon(name: str) -> str:
    """«г. Ташкент», «Юнусабад», «санкт петербург» -> название, как его знает программа. Незнакомое не меняем."""
    plain = _PLACE.sub("", " ".join(name.lower().split()))
    return _KNOWN.get(_flat(plain)) or _AVITO.get(_flat(plain), plain)


def district(name: str) -> str:
    """Район Ташкента -> город. Не район: пусто."""
    return "ташкент" if _flat(_PLACE.sub("", name.lower())) in {_flat(d) for d in DISTRICTS} else ""


def known(name: str) -> bool:
    """Знает ли программа такой город. Незнакомый ищем как есть, но предупреждаем: вдруг опечатка."""
    place = canon(name)
    return _flat(place) in _KNOWN or _flat(place) in _AVITO or place in _SAME


_LEAD = r"[\s,]+(?:в|во|по|из|г\.?|g\.|гор\.?|город\w*|in|from)$"
_LADA = re.compile(r"(?:^|\s)(?:лада|лады|ладу|ваз)$", re.I)


def inner_city(text: str) -> tuple[str, str]:
    """Город в начале или в середине: «ташкент iphone 13», «iphone 13 ташкент 128». Без номера модели и предлога
    это может быть и название («часы Москва ссср»), тогда не трогаем."""
    words = text.split()
    for size in (3, 2, 1):
        for at in range(len(words) - size):
            name = _flat(" ".join(words[at:at + size]))
            if name not in _KNOWN or name in _SKIP or (name == "самара" and _LADA.search(" ".join(words[:at]))):
                continue
            before = " ".join(words[:at])
            head = re.sub(_LEAD, "", " " + before, flags=re.I).strip()
            rest = f"{head} {' '.join(words[at + size:])}".strip(" ,")
            if re.search(r"\d", rest) or head != before.strip():
                return rest, _KNOWN[name]
    return text, ""


def tail_city(text: str) -> tuple[str, str]:
    """Город в конце запроса: «iphone 13 в нижнем новгороде» -> («iphone 13», «нижний новгород»). Нет: пусто."""
    words = text.split()
    for size in (3, 2, 1):
        name = _flat(" ".join(words[-size:]))
        if len(words) > size and name in _KNOWN and name not in _SKIP:
            if name == "самара" and _LADA.search(" ".join(words[:-size])):
                continue  # это машина, а не город
            rest = re.sub(_LEAD, "", " ".join(words[:-size]), flags=re.I)
            typed = words[-1].strip(",.")  # «Tashkent» показываем так, как написали
            return rest.rstrip(" ,"), typed if size == 1 and typed.lower() in ENGLISH and typed.isascii() else _KNOWN[name]
    return text, ""


def split_words(text: str) -> list[str]:
    return [w.strip() for w in (text or "").split(",") if w.strip()]


def _plain(text: str) -> str:
    """Без регистра и надстрочных знаков: «Malmö» и «malmo» одно и то же."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def cities_for(city: str, source: str) -> list[str]:
    """Города для площадки: «Ташкент» не должен резать выдачу Avito."""
    own = CITIES.get(source, {})
    other = {c for key, names in CITIES.items() if key != source for c in names} - set(own)
    wanted = (canon(x) for x in split_words(city))
    return [c for c in wanted if c not in other and _LAND.get(c, REGISTRY[source].country) == REGISTRY[source].country]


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


def fits(city: str, item: Listing, asked: bool = True) -> bool:
    """Подходит ли объявление. Чего площадка не сообщает, то не отбрасываем. asked=False: город у площадки не спрашивали."""
    if not filters(city, item.source) or asked and city_id(city, item.source) is not None:
        return True  # во втором случае уже отфильтровала площадка
    place = _plain(f"{item.city} {item.region}")
    place_latin = _to_latin(place)  # «Almaty» находит «Алматы»: сравниваем и латиницей
    names = {n for name in cities_for(city, item.source) for n in _SAME.get(name, {name})}
    return any(_plain(name) in place or latin(name) in place or latin(name) in place_latin for name in names)
