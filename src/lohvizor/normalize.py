from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache

from rapidfuzz import fuzz

from . import colors

_PUNCT = re.compile(r"[^\wа-яё]+", re.IGNORECASE)
_STOP = {
    "продам", "продаю", "продается", "продаётся", "продажа", "новый", "новая",
    "б/у", "бу", "срочно", "торг", "недорого", "оригинал", "оригинальный",
    "в", "на", "и", "с", "по", "для", "из", "от", "до", "шт", "штука",
}
# латиница/кириллица и узбекские варианты → единый токен
ALIASES = {
    "айфон": "iphone", "айфона": "iphone", "айфони": "iphone", "iphone": "iphone",
    "самсунг": "samsung", "самсунга": "samsung", "samsung": "samsung",
    "сяоми": "xiaomi", "ксиоми": "xiaomi", "xiaomi": "xiaomi", "redmi": "xiaomi",
    "сяомі": "xiaomi", "ксиаоми": "xiaomi",
    "ноутбук": "laptop", "ноут": "laptop", "laptop": "laptop", "ноутбуки": "laptop",
    "макбук": "macbook", "macbook": "macbook", "мак": "macbook",
    "плейстейшн": "playstation", "плейстейшен": "playstation",
    "сони": "sony", "sony": "sony",
    "ايفون": "iphone", "آيفون": "iphone", "아이폰": "iphone", "アイフォン": "iphone",
    "série": "series", "serie": "series", "سيريس": "series", "сериес": "series",
    "برو": "pro", "ماكس": "max", "ميني": "mini", "بلس": "plus",
    "эпл": "apple", "apple": "apple",
    "телефон": "phone", "смартфон": "phone", "phone": "phone",
    "пылесос": "vacuum", "плойка": "styler", "стайлер": "styler",
    "airwrap": "airwrap", "dyson": "dyson",
    # линейка модели по-русски: без этого «Айфон 13 Про Макс» считался обычным iPhone 13
    "про": "pro", "макс": "max", "промакс": "pro max", "promax": "pro max", "мини": "mini",
    "плюс": "plus", "ультра": "ultra", "эйр": "air", "аир": "air", "эир": "air",
    "аирподс": "airpods", "эйрподс": "airpods", "эирподс": "airpods",
    "ayfon": "iphone", "aifon": "iphone", "ayfoni": "iphone",  # так пишут на OLX.uz латиницей
    # бренды и модели, которые на площадках пишут по-русски: «Айпад», «Нинтендо Свитч», «Макбук М1»
    "айпад": "ipad", "айпада": "ipad", "аймак": "imac", "вотч": "watch", "эпл-вотч": "apple watch",
    "м1": "m1", "м2": "m2", "м3": "m3", "м4": "m4",
    "редми": "xiaomi", "нот": "note", "поко": "poco", "хуавей": "huawei", "хуавэй": "huawei",
    "хонор": "honor", "реалми": "realme", "пиксель": "pixel", "гугл": "google", "нокиа": "nokia",
    "нинтендо": "nintendo", "свитч": "switch", "иксбокс": "xbox", "хбокс": "xbox", "дайсон": "dyson",
    "джбл": "jbl", "маршал": "marshall", "гоупро": "gopro", "drone": "дрон",
    # Galaxy это Samsung: «galaxy s23» находит «Samsung S23», «samsung s23» находит «Galaxy S23»
    "галакси": "samsung", "галаксі": "samsung", "galaksi": "samsung", "galaxy": "samsung",
    "noutbuk": "laptop", "telefon": "phone",  # узбекская латиница
    # вещи для дома на OLX.uz пишут и латиницей: сводим к русскому корню, чтобы «Телевизоры» тоже находились
    "televizor": "телевизор", "konditsioner": "кондиционер", "kondisioner": "кондиционер",
    "xolodilnik": "холодильник", "holodilnik": "холодильник", "muzlatgich": "холодильник",
    "velosiped": "велосипед", "kompyuter": "компьютер", "planshet": "планшет",
    # машины: на OLX.uz самый большой раздел, пишут и «Кобальт», и «Cobalt», и «Kobalt»
    "шевроле": "chevrolet", "shevrole": "chevrolet", "кобальт": "cobalt", "кобалт": "cobalt", "kobalt": "cobalt",
    "джентра": "gentra", "жентра": "gentra", "jentra": "gentra", "нексия": "nexia", "нексиа": "nexia",
    "neksiya": "nexia", "neksia": "nexia", "спарк": "spark", "малибу": "malibu", "дамас": "damas",
    "матиз": "matiz", "лачетти": "lacetti", "лачети": "lacetti", "ласетти": "lacetti", "lasetti": "lacetti",
    "каптива": "captiva", "трекер": "tracker", "оникс": "onix", "эквинокс": "equinox", "тахо": "tahoe",
    "траверс": "traverse", "тойота": "toyota", "камри": "camry", "хендай": "hyundai", "хундай": "hyundai",
    "хёндай": "hyundai", "хенде": "hyundai", "соната": "sonata", "элантра": "elantra", "солярис": "solaris",
    "киа": "kia", "кия": "kia", "к5": "k5", "спортейдж": "sportage", "рио": "rio", "бмв": "bmw",
    "мерседес": "mercedes", "мерс": "mercedes", "лексус": "lexus", "ауди": "audi", "фольксваген": "volkswagen",
    "поло": "polo", "лада": "lada", "приора": "priora", "веста": "vesta", "гранта": "granta", "нива": "niva",
    "бид": "byd", "чери": "chery", "тигго": "tiggo", "джили": "geely", "монджаро": "monjaro", "хавал": "haval",
    "тико": "tico",
    # квартиры: «2 xonali kvartira» и «2-комн. квартира» это та же «2 комнатная квартира»
    "kvartira": "квартира", "kvartirasi": "квартира", "xonali": "комнатная", "комн": "комнатная",
    "комнатную": "комнатная", "комнатной": "комнатная",
}
# «ps5», «PS 5», «пс4»: номер приставки остаётся, иначе запрос «ps5» находил PlayStation 4
# «Play Station 5», «Playstaion», «плейстейшин», «بلايستيشن»: пишут кто как, а приставка одна
_SPELLED = re.compile(r"(?<!\w)(?:play\s?(?:st?ation|staion|stion|statoin|staton)|playsatiton|plays?teyshon"
                      r"|пл[еэ]й?\s?ст[еэ]й?ш[иеыэ]?н|плейсштейсон|بلا?ي\s?ستي?شن)(?=\s?[1-5٥](?!\d)|pro|\W|$)", re.IGNORECASE)
CONSOLE = re.compile(r"(?<![a-zа-я0-9])(?:ps|пс)\s?([1-5])(?!\d)")
PS_PLUS = re.compile(r"(?<![a-zа-я0-9])(?:ps|пс)\s?(?:plus|плюс)(?![a-zа-я])")
GB = re.compile(r"(\d+)\s*(gb|гб|тб|tb|мб|mb)\b", re.IGNORECASE)
# «айфон13», «airpods pro2», «ноут12»: номер слитно и по-русски
GLUED = re.compile(r"((?<![a-zа-я])(?:iphone|pixel|note|ipad|watch|promax|pro|айфон|айпад|редми|про|макс|самсунг|пиксель)(?=\d)|(?<=\d)(?=(?:promax|pro|max|mini|plus|ultra|fe|lite|промакс|про|макс|мини|плюс|ультра)(?![a-zа-я])))()", re.IGNORECASE)
UNIT = {"gb": "g", "гб": "g", "тб": "t", "tb": "t", "мб": "m", "mb": "m"}
INCH = re.compile(r"(\d{2}(?:[.,]\d)?)\s*(\"|”|дюйм|inch)", re.IGNORECASE)
# «S24+», «A54+»: плюс после модели это версия Plus. «iPhone 13 + чехол» с пробелом не трогаем
# «Grade B+» и «128gb+ чехол» тоже не она
PLUS_SIGN = re.compile(r"(?<=[0-9a-z])(?<!(?<!\w)[a-z])(?<![gt]b)\+(?![\w+])")


# «i phone 13»; «самсунг с23» с русской «с»; «редми ноут 12» это Redmi Note, а не ноутбук
_I_PHONE = re.compile(r"(?<!\w)(?:i\s+phone|ай\s+фон)(?=\s?\d|\s|$)")
_RU_GALAXY = re.compile(r"(?<!\w)((?:самсунг|samsung|галакси|galaxy)\s+)([са])\s?(?=\d{2}(?!\d))")
_RU_NOTE = re.compile(r"(?<!\w)((?:редми|redmi)\s+)ноут(?=\s?\d)")
_TWINS = str.maketrans("аеорсухкмтвні", "aeopcyxkmtbhi")
_MIXED = re.compile(r"[^\W_]+")


def respell(text: str) -> str:
    """PlayStation, как бы её ни написали, одним словом."""
    return _SPELLED.sub("playstation", text)


def one_script(text: str) -> str:
    """«аkg» с русской «а» превращается в «akg»: так пишут, чтобы обойти поиск, или по ошибке раскладки."""
    def fix(m: re.Match[str]) -> str:
        word = m[0]
        swapped = word.lower().translate(_TWINS)
        # меняем только слова, где латиница уже есть, а вся кириллица похожа на неё
        return swapped if re.search(r"[a-z]", word, re.I) and re.search(r"[а-яёі]", word, re.I) and swapped.isascii() else word
    return _MIXED.sub(fix, text)


@lru_cache(maxsize=20000)
def norm_text(text: str) -> str:
    t = one_script((text or "").lower().replace("ё", "е"))
    t = PLUS_SIGN.sub(" plus", t)
    t = _RU_NOTE.sub(r"\1note", _RU_GALAXY.sub(lambda m: m[1] + ("s" if m[2] == "с" else "a"), _I_PHONE.sub("iphone", t)))
    # «128 гб» и «128GB» — один и тот же объём памяти
    t = GB.sub(lambda m: m.group(1) + UNIT[m.group(2).lower()], t)
    t = GLUED.sub(lambda m: f"{m[1]} {m[2]}", t)  # «iphone13» и «13mini» пишут слитно
    t = CONSOLE.sub(r"playstation \1", _PUNCT.sub(" ", respell(t))).strip()
    t = PS_PLUS.sub("psplus", t)  # подписка PS Plus, а не версия Plus
    toks = [ALIASES.get(w, w) for w in t.split()]
    return " ".join(w for w in toks if w and w not in _STOP)


@lru_cache(maxsize=20000)  # подбор пар сравнивает одни и те же названия сотни раз
def tokens(text: str) -> frozenset[str]:
    return frozenset(norm_text(text).split())


@lru_cache(maxsize=20000)
def specs(text: str) -> frozenset[str]:
    low = (text or "").lower()
    out = set()
    for m in GB.finditer(low):
        out.add(f"mem:{m.group(1)}{UNIT[m.group(2).lower()]}")
    for m in INCH.finditer(low):
        out.add(f"size:{m.group(1).replace(',', '.')}")
    return frozenset(out)


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    inter = ta & tb
    jacc = len(inter) / len(ta | tb)
    fuzzy = fuzz.token_set_ratio(a, b) / 100.0
    # модель/бренд критичнее остального текста, поэтому Jaccard доминирует
    return round(0.7 * jacc + 0.3 * fuzzy, 4)


def keyword_ok(title: str, must: list[str], exclude: list[str]) -> bool:
    low = norm_text(title)
    if must and not all(norm_text(k) in low for k in must):
        return False
    return not any(norm_text(x) in low for x in exclude)


# производитель, которого продавцы часто не пишут: «iPhone 13» без «Apple», «Pixel 7» без «Google»
MAKER = {"apple": {"iphone", "ipad", "macbook", "airpods", "imac"}, "google": {"pixel"},
         "sony": {"playstation"}, "xiaomi": {"poco"}}


def title_has(title: str, query: str) -> bool:
    """Все слова запроса есть в заголовке. Число «13» не находится внутри «130», модель «a5» внутри «a54»."""
    query, asked = colors.split(query)  # цвет в заголовке пишут не все: без него подходит, с другим нет
    if not colors.fits(title, asked):
        return False
    norm = norm_text(title)
    words = norm_text(query).split()
    for word in words:
        if MAKER.get(word, set()) & set(words):
            continue  # «apple iphone 13» находит и «iPhone 13»: Apple тут и так понятен
        mem = re.fullmatch(r"(\d+)g", word)
        if mem and int(mem[1]) >= 16:  # «128gb» в запросе находит и «iPhone 13 128» без «гб»
            if not re.search(rf"(?<!\d){mem[1]}(?!\d)", norm):
                return False
        elif word[0].isdigit() or word[-1].isdigit():
            pattern = (rf"(?<!\d){re.escape(word)}" if word[0].isdigit() else re.escape(word)) \
                + (r"(?!\d)" if word[-1].isdigit() else "")
            if not re.search(pattern, norm):
                return False
        elif len(word) <= 2:  # «s» в «xbox series s» иначе находилась бы внутри «series»
            if not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", norm):
                return False
        elif word not in norm:
            return False
    return True


# Слова ищем с начала слова: иначе «нов» находится в «Новосибирске» и «обновлении», «new» в «renewed».
_USED = re.compile(
    r"(?<!\w)(?:used|не\s*нов|б/у|бу(?!\w)|б\.у|бывш|gebraucht|usado|używan|d['’]\s?occasion|usato|second[\s-]?hand|ishlatilgan"
    r"|қолданыл|колдонулг|refurb|renewed|восстанов|как\s*нов|wie\s*neu|like\s*new|neuwertig"
    # узбекское «как новый» и «идеальное состояние» пишут про б/у; «b/u» латиницей и «ишлатилган» кириллицей
    r"|yangidek|yangiday|янгидек|ideal\s+holat|идеальн\w*\s+состоя|b/u(?!\w)|ишлатилган)|中古|중고", re.I)
# латинские слова только целиком: «New Balance», «New York», «Neutrogena», «news» это не состояние
_NEW = re.compile(
    r"(?<!\w)(?:нов(?!осиб|огод|город|оросс|окузн|очерк|ый\s+уренг)|запечат|yangi(?!yo|yu|obod|bozor|hayot|ariq|qo|yer)|янги(?!йул|обод|ҳаёт|хаёт)|жаңа|жаңы"
    r"|(?:new(?!\s+(?:balance|york|era|age|look|zealand|jersey|delhi|orleans))|neu(?:e[nrms]?)?|nuev[oa]s?|novo"
    r"|now[yae]|nouveau|nouvelle|neuf|neuve|nuov[oa]|sealed|unused)(?!\w))|未使用|새상품", re.I)


def condition_kind(condition: str, title: str = "") -> str:
    """Состояние в одном виде для фильтра: `new`, `used` или пусто, если площадка молчит."""
    for text in (condition, title):
        if not (text or "").strip():
            continue
        if _USED.search(text):  # «не новый», «как новый» и «used like new» это б/у
            return "used"
        if _NEW.search(text):
            return "new"
    return ""


def published_ts(value: str) -> float | None:
    """ISO у OLX, миллисекунды у Avito."""
    if not value:
        return None
    try:
        num = float(value)
    except ValueError:
        try:
            return datetime.fromisoformat(value).timestamp()
        except ValueError:
            return None
    return num / 1000 if num > 1e11 else num
