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
    "пылесос": "vacuum", "пилосос": "vacuum", "пилесос": "vacuum", "пылисос": "vacuum", "плойка": "styler", "стайлер": "styler",
    "airwrap": "airwrap", "dyson": "dyson",
    # линейка модели по-русски: без этого «Айфон 13 Про Макс» считался обычным iPhone 13
    "про": "pro", "макс": "max", "промакс": "pro max", "promax": "pro max", "мини": "mini",
    "плюс": "plus", "ультра": "ultra", "эйр": "air", "аир": "air", "эир": "air",
    "сдаю": "аренда", "сдам": "аренда", "сдается": "аренда", "сдаем": "аренда", "сдает": "аренда", "аренду": "аренда", "аренды": "аренда",
    "ijara": "аренда", "ijaraga": "аренда",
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
    "джентра": "gentra", "гентра": "gentra", "жентра": "gentra", "jentra": "gentra", "нексия": "nexia", "нексиа": "nexia",
    "neksiya": "nexia", "neksia": "nexia", "спарк": "spark", "малибу": "malibu", "дамас": "damas",
    "матиз": "matiz", "лачетти": "lacetti", "лачети": "lacetti", "ласетти": "lacetti", "lasetti": "lacetti",
    "каптива": "captiva", "трекер": "tracker", "оникс": "onix", "эквинокс": "equinox", "тахо": "tahoe",
    "траверс": "traverse", "тойота": "toyota", "камри": "camry", "хендай": "hyundai", "хундай": "hyundai",
    "хёндай": "hyundai", "хенде": "hyundai", "соната": "sonata", "элантра": "elantra", "солярис": "solaris",
    "киа": "kia", "кия": "kia", "к5": "k5", "спортейдж": "sportage", "рио": "rio", "бмв": "bmw",
    "мерседес": "mercedes", "мерс": "mercedes", "лексус": "lexus", "ауди": "audi", "фольксваген": "volkswagen",
    "поло": "polo", "лада": "lada", "ладу": "lada", "приора": "priora", "веста": "vesta", "гранта": "granta", "нива": "niva",
    "бид": "byd", "чери": "chery", "тигго": "tiggo", "джили": "geely", "монджаро": "monjaro", "хавал": "haval",
    "тико": "tico", "хонда": "honda", "фит": "fit", "цивик": "civic", "аккорд": "accord", "королла": "corolla", "тайота": "toyota",
    "ниссан": "nissan", "мазда": "mazda", "субару": "subaru", "форд": "ford", "опель": "opel", "kobilt": "cobalt", "кобилт": "cobalt", "коболт": "cobalt", "кобольт": "cobalt",
    # марки и вещи, которые пишут с ошибкой или по-русски
    "lenova": "lenovo", "леново": "lenovo", "ленова": "lenovo", "ленво": "lenovo", "делонги": "delonghi", "delongi": "delonghi", "deloghi": "delonghi", "delonghii": "delonghi",
    "макита": "makita", "expres": "ekspres", "espres": "ekspres", "шурупаверт": "шуруповерт", "шуроповерт": "шуруповерт", "крассовки": "кроссовки", "кросовки": "кроссовки", "кросівки": "кроссовки",
    # марки по-русски: по «кроссовки найк» терялись все «Nike»
    "найк": "nike", "адидас": "adidas", "асус": "asus", "делл": "dell", "эйсер": "acer", "асер": "acer", "бош": "bosch", "кэнон": "canon", "кенон":
    "canon", "никон": "nikon", "ямаха": "yamaha", "элджи": "lg", "филипс": "philips", "пума": "puma", "рибок": "reebok", "штиль": "stihl", "хускварна":
    "husqvarna", "девольт": "dewalt", "девалт": "dewalt", "метабо": "metabo", "хитачи": "hitachi", "панасоник": "panasonic", "тошиба": "toshiba", "хайер":
    "haier", "хаер": "haier", "индезит": "indesit", "аристон": "ariston", "браун": "braun", "тефаль": "tefal", "касио": "casio", "ролекс": "rolex",
    "шкода": "skoda", "рено": "renault", "пежо": "peugeot", "ситроен": "citroen", "вольво": "volvo", "митсубиси": "mitsubishi", "мицубиси": "mitsubishi",
    "сузуки": "suzuki", "инфинити": "infiniti", "порше": "porsche", "дэу": "daewoo", "пассат": "passat", "октавия": "octavia", "логан": "logan", "дастер":
    "duster", "прадо": "prado", "лего": "lego", "стимдек": "steamdeck", "мерида": "merida", "айфоне": "iphone", "pc": "пк",
    "kolyaska": "коляска", "kolyaskasi": "коляска", "monitor": "монитор", "монітор": "монитор", "divan": "диван",
    # квартиры: «2 xonali kvartira» и «2-комн. квартира» это та же «2 комнатная квартира»
    "kvartira": "квартира", "kvartirasi": "квартира", "xonali": "комнатная", "комн": "комнатная",
    "комнатную": "комнатная", "комнатной": "комнатная",
    # одно и то же разными словами: «Экран iPhone 13» и «дисплей iphone 13», «Резина R16» и «шины r16»
    "экран": "дисплей", "displey": "дисплей", "ekran": "дисплей", "резина": "шина", "резину": "шина", "резины": "шина",
}
# «ps5», «PS 5», «пс4»: номер приставки остаётся, иначе запрос «ps5» находил PlayStation 4
# «Play Station 5», «Playstaion», «плейстейшин», «بلايستيشن»: пишут кто как, а приставка одна
_SPELLED = re.compile(r"(?<!\w)(?:play\s?(?:st?ation|staion|stion|statoin|staton)|playsatiton|plays?teyshon"
                      r"|пл[еэ]й?\s?ст[еэ]й?[шщ][иеыэ]?н|плейсштейсон|بلا?ي\s?ستي?شن)(?=\s?[1-5٥](?!\d)|pro|\W|$)", re.IGNORECASE)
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
_RU_GALAXY = re.compile(r"(?<!\w)((?:самсунг|samsung|галакси|galaxy)\s+)([саsa])\s?(?=\d{2}(?!\d))")
# опечатки продавцов перед номером модели: «Samsun S23», «iphon 13»
_SLIPS = ((re.compile(r"(?<!\w)(?:samsun|samasung|samsumg|samsng|samung|sumsung|samsyng|самсун|сумсунг|самсунк)(?=\s+(?:galaxy|галакси|note|[saса]\s?\d))"), "samsung"),
          (re.compile(r"(?<!\w)нр(?!\w)"), "hp"),  # «НР» русскими буквами
          (re.compile(r"(?<!\w)de\s+longhi(?!\w)"), "delonghi"),
          (re.compile(r"(?<!\w)x\s+box(?!\w)"), "xbox"), (re.compile(r"(?<!\w)airpod(?!\w)"), "airpods"),
          (re.compile(r"(?<!\w)go\s+pro(?=\s+(?:hero|max|\d))"), "gopro"), (re.compile(r"(?<!\w)пральн\w+"), "стиральная"),
          (re.compile(r"(?<!\w)vw(?!\w)"), "volkswagen"), (re.compile(r"(?<!\w)r([3579])\s+(?=\d{4})"), r"ryzen \1 "),
          # «самокат электрический» и «электросамокат» это одно и то же
          (re.compile(r"(?<!\w)[эе]лектр(?:о|ическ\w+|ичн\w+|онн\w+)[\s-]?(?=(?:самокат|велосипед|скутер)\w*)"), "электро"),
          (re.compile(r"(?<!\w)((?:самокат|велосипед|скутер)\w*)\s+электр(?:ическ|онн)\w+"), r"электро\1"),
          (re.compile(r"(?<!\w)(?:iphon|ipone|iphne|ihpone|iphnoe|афон|айфо|айфн|аифон)(?=\s?\d{1,2}(?!\d))"), "iphone"))
_IPHONE_PM = re.compile(r"(?<!\w)((?:iphone|айфон)\s?\d{2})\s?(?:pm|пм)(?!\w)")  # «iPhone 13 PM» это Pro Max
_IPHONE_X = re.compile(r"(?<!\w)(iphone|айфон)(?=(?:x[rs]?|se)(?:\s?max)?(?!\w))")
_RU_NOTE = re.compile(r"(?<!\w)((?:редми|redmi)\s+)(?:ноуте?|ноте?|not|nout)(?=\s?\d)")
# «2 комнаты», «двухкомнатная», «2-к. квартира»: одна и та же «2 комнатная»
_ROOMS = re.compile(r"(?<!\w)(\d)\s?-?\s?(?:х|ух|ех)?\s?-?\s?(?:комнат\w*|комн(?!\w)\.?|к\.?(?=\s+(?:квартир|kvartir)))")
_FLAT = re.compile(r"(\d комнатная)\s*кв(?!\w)(?!\.?\s*м)\.?")  # «2-комн. кв.»
_FLAT_WORD = re.compile(r"(?<!\w)(одн|дв)ушк\w+")  # «двушка»
_ROOM_WORD = re.compile(r"(?<!\w)(одно|двух|трех|четырех)комнатн\w+")
_ROOM_NUM = {"одно": "1", "двух": "2", "трех": "3", "четырех": "4"}
_INNER_QUOTE = re.compile(r"(?<=\w)['‘ʻ’ʼ`](?=\w)")  # «Levi's» и «levis»
_TWINS = str.maketrans("аеорсухкмтвні", "aeopcyxkmtbhi")
_MIXED = re.compile(r"[^\W_]+")


# невидимое: мягкий перенос, «пробелы нулевой ширины», точка над турецкой i после lower()
HIDDEN = re.compile("[\u00ad\u034f\u0307\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufe00-\ufe0f\ufeff]")
_WIDE = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)} | {0x3000: 0x20}  # «ｉｐｈｏｎｅ»
_GREEK = str.maketrans("αβεικνορτυχΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "abeikvoptuxABEZHIKMNOPTYX")
_GREEK_MIXED = re.compile(r"(?=\w*[a-z])(?=\w*[α-ω])\w+", re.I)


def plain_letters(text: str) -> str:
    """Буквы, которые выглядят как латиница, но ею не являются."""
    return _GREEK_MIXED.sub(lambda m: m[0].translate(_GREEK), text.translate(_WIDE)).replace("ı", "i")  # турецкая «ıphone»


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


_CYRILLIC = re.compile(r"[а-яі]+")
# окончания, по которым «коляску» и «коляска» это одно слово. «Домкрат» и «дом» разные: «крат» не окончание
_ENDS = ("иями|ями|ами|ьями|ьев|ьям|ьях|ого|его|ому|ему|ыми|ими|иях|иям|ой|ей|ою|ею|ые|ие|ом|ем|ам|ям|ах|ях|ов|ев|ий|ый|ая|яя|ое|ее"
         "|ую|юю|ым|им|ых|их|ье|ья|ью|ьи|ии|ию|ия|а|я|ы|и|у|ю|е|о|ь|й")
_END = re.compile(rf"(?:{_ENDS})$")
_OWN = {"редми": "redmi", "поко": "poco", "галакси": "galaxy"}  # внутри это Xiaomi и Samsung, но на площадке ищем линейку
_SORTS = {"vacuum", "laptop", "styler", "phone"}  # это наши общие имена вещей, а не марки: искать по ним на площадке нельзя
_MODEL_WORDS = {"pro", "max", "mini", "plus", "ultra", "air", "note", "series"}


@lru_cache(maxsize=20000)
def _alias(word: str) -> str:
    """Общее имя слова: «айфон» и «айфоны» это iphone."""
    if word in ALIASES:
        return ALIASES[word]
    if len(word) > 4 and _CYRILLIC.fullmatch(word):
        for size in (1, 2, 3):
            base = ALIASES.get(word[:-size]) if len(word) - size >= 4 and _END.fullmatch(word[-size:]) else None
            if base and base not in _MODEL_WORDS:
                return base
    return word


# «авто» это и «автомобиль»: такие слова всегда начало другого
_PREFIXES = {"авто", "мото", "вело", "фото", "аудио", "видео", "кино", "радио", "электро"}
_LATIN_ENDS = ("s|es|i|y|e|a|u|en|er|n|em|im|ow|ow|ni|ga|da|lar|lari|larni|ning")


@lru_cache(maxsize=4000)
def word_rx(word: str) -> re.Pattern[str]:
    """Слово запроса в нормализованном названии: в любой форме, но не куском чужого слова."""
    body = re.escape(word)
    if len(word) <= 2:  # «s» в «xbox series s» иначе находилась бы внутри «series»
        return re.compile(rf"(?<!\w){body}(?!\w)")
    if _CYRILLIC.fullmatch(word):
        if word in _PREFIXES:
            return re.compile(rf"(?<!\w){body}")
        end = next((m for size in (4, 3, 2, 1) if len(word) - size >= 3 and (m := _END.fullmatch(word[-size:]))), None)
        stem = word[:-len(end[0])] if end else word
        stems = {word, stem}
        if len(stem) > 3 and re.search(r"[^аеиоуыэюяь][кнцлр]$", stem):  # «кроссовки» и «кроссовок»
            stems |= {f"{stem[:-1]}{v}{stem[-1]}" for v in "ое"}
        if len(stem) > 4 and re.search(r"[^аеиоуыэюя][ое][кнцлр]$", stem):  # «носок» и «носки»
            stems.add(stem[:-2] + stem[-1])
        forms = rf"(?<!\w)(?:{'|'.join(sorted(stems, key=len, reverse=True))})(?:{_ENDS})?(?!\w)"
        # «самокат» есть и в «электросамокат», но «аквариумные рыбки» это не аквариум
        return re.compile(rf"{forms}|{body}(?:{_ENDS})?(?!\w)" if len(word) > 4 else forms)
    if not re.fullmatch(r"[a-z\u00df-\u024f]+", word) or len(word) > 5:
        return re.compile(body)  # длинное слово случайно внутри другого не окажется
    glued = "" if len(word) < 4 else rf"|{body}(?!\w)"  # «sofa» в «ecksofa»
    return re.compile(rf"(?<!\w){body}(?:{_LATIN_ENDS}|\w*\d\w*)?(?!\w){glued}")


# видеокарта, процессор и часы пишутся по-разному, а модель одна: «RTX3070Ti», «RTX-3070 Ti»; «Core i5», «i5»; «Watch Series 9», «Watch 9»
_CARDS = re.compile(r"(?<![a-z])(rtx|gtx|rx)[\s-]?(\d{3,4})\s?-?(ti|super|xtx|xt)?(?![a-z0-9])")
_CORE = re.compile(r"(?<!\w)(?:intel\s+)?core\s+(?=i[3579](?!\w))")
_WATCH = re.compile(r"(?<!\w)(watch)\s+series\s+(?=\d)")
_GLUED_NAMES = re.compile(r"(?<!\w)(steam|macbook|playstation|air|star)(deck|air|pro|max|wars|[1-5](?!\d))(?!\w)")
# «швейная машинка» и «швейная машина»; игрушечную машинку не трогаем
_LAUNDRY = re.compile(r"(?<!\w)((?:стиральн|швейн|пральн)\w*\s+(?:[^\W\d]+\s+)?)машинк\w*")
_SERIES_X = re.compile(r"(?<!\w)(?:xbox|хбокс|иксбокс)\s+(?:series|сери[еэя]с?|сириес)\s*([xsхс])(?!\w)", re.I)
_STATION = re.compile(r"(?<!\w)(?:(?:sony|сони)\s+)?(?:playstation|ps|пс)\s?([1-5])(?!\d)", re.I)
_MAKER_FIRST = re.compile(r"(?<!\w)(?:apple|эпл)\s+(?=iphone|ipad|macbook|airpods|imac|айфон|айпад|макбук)", re.I)


@lru_cache(maxsize=4000)
def one_name(query: str) -> str:
    """Запрос в одном виде, как бы его ни написали: «пс5», «Sony PlayStation 5» и «PlayStation5» ищут одно и то же."""
    q = respell(_I_PHONE.sub("iphone", query.lower()))
    q = " ".join(GLUED.sub(lambda m: f"{m[1]} {m[2]}", q).split())  # «iphone15 pro», «айфон13»
    q = _RU_GALAXY.sub(lambda m: m[1] + ("s" if m[2] in "сs" else "a"), q)  # «самсунг с9», «samsung s 23»
    q = _STATION.sub(r"playstation \1", q)
    q = _SERIES_X.sub(lambda m: "xbox series " + {"х": "x", "с": "s"}.get(m[1], m[1]), q)
    q = _CARDS.sub(lambda m: " ".join(x for x in m.groups() if x), q)
    q = _GLUED_NAMES.sub(r"\1 \2", _WATCH.sub(r"\1 ", _CORE.sub("", q)))
    q = _MAKER_FIRST.sub("", q)
    return latin_query(q) or q


def latin_query(query: str) -> str:
    """«хендай соната» -> «hyundai sonata». Пусто, если русских названий марок в запросе нет."""
    def name(word: str) -> str:
        if re.fullmatch(r"[ас]\d{2}", word.lower()):  # «самсунг а54» с русской «а»
            return {"а": "a", "с": "s"}[word[0].lower()] + word[1:]
        known = _OWN.get(word.lower()) or _alias(word.lower())
        return known if _CYRILLIC.fullmatch(word.lower()) and known.isascii() and known not in _SORTS else word
    words = query.split()
    out = [name(w) for w in words]
    return " ".join(out) if out != words else ""


@lru_cache(maxsize=20000)
def norm_text(text: str) -> str:
    t = one_script(HIDDEN.sub("", plain_letters(text or "").lower()).replace("ё", "е"))
    t = _INNER_QUOTE.sub("", t).replace("_", " ")
    t = _LAUNDRY.sub(r"\1машина", t)
    t = _GLUED_NAMES.sub(lambda m: f"{m[1]} {m[2]}", _CARDS.sub(lambda m: " ".join(x for x in m.groups() if x), t))
    t = _WATCH.sub(r"\1 ", _CORE.sub("", t))
    for rx, brand in _SLIPS:
        t = rx.sub(brand, t)
    t = _IPHONE_X.sub(r"\1 ", _IPHONE_PM.sub(r"\1 pro max", t))
    t = _ROOMS.sub(r"\1 комнатная", _ROOM_WORD.sub(lambda m: f"{_ROOM_NUM[m[1]]} комнатная", t))
    t = _FLAT.sub(r"\1 квартира", _FLAT_WORD.sub(lambda m: ("1" if m[1] == "одн" else "2") + " комнатная квартира", t))
    t = PLUS_SIGN.sub(" plus", t)
    t = _RU_NOTE.sub(r"\1note", _RU_GALAXY.sub(lambda m: m[1] + ("s" if m[2] in "сs" else "a"), _I_PHONE.sub("iphone", t)))
    # «128 гб» и «128GB» — один и тот же объём памяти
    t = GB.sub(lambda m: m.group(1) + UNIT[m.group(2).lower()], t)
    t = GLUED.sub(lambda m: f"{m[1]} {m[2]}", t)  # «iphone13» и «13mini» пишут слитно
    t = CONSOLE.sub(r"playstation \1", _PUNCT.sub(" ", respell(t))).strip()
    t = PS_PLUS.sub("psplus", t)  # подписка PS Plus, а не версия Plus
    toks = [_alias(w) for w in t.split()]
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
# машины на OLX.uz тоже пишут без марки: «Cobalt 2020 4 pozitsiya»
CARS = {"chevrolet": {"cobalt", "gentra", "nexia", "spark", "malibu", "damas", "matiz", "lacetti", "captiva", "tracker", "onix",
                      "equinox", "tahoe", "traverse", "monza", "aveo", "cruze"},
        "daewoo": {"nexia", "gentra", "matiz", "damas", "tico", "lacetti"},
        "honda": {"fit", "civic", "accord"}, "toyota": {"camry", "corolla", "prado", "highlander", "yaris"}, "hyundai": {"sonata", "elantra", "solaris", "tucson", "creta", "accent"},
        "kia": {"k5", "sportage", "sorento", "cerato", "optima", "rio"}, "lada": {"priora", "vesta", "granta", "niva", "kalina", "largus"},
        "nissan": {"qashqai", "almera", "teana", "juke", "leaf"}, "ford": {"mondeo", "fiesta", "kuga"},
        "opel": {"astra", "corsa", "insignia", "vectra", "zafira"}, "renault": {"logan", "duster", "megane", "clio", "sandero"},
        "skoda": {"octavia", "fabia", "superb", "kodiaq"}, "mitsubishi": {"lancer", "outlander", "pajero"}, "subaru": {"forester", "impreza", "outback"},
        "volkswagen": {"golf", "polo", "tiguan", "passat", "jetta"}, "chery": {"tiggo"}, "geely": {"monjaro"}, "bmw": set(), "mercedes": set(),
        "audi": set(), "lexus": set(), "haval": set(), "byd": set()}
MAKER |= {maker: models for maker, models in CARS.items() if models}
CAR_WORDS = frozenset(CARS).union(*CARS.values())
_CAR_TOYS = re.compile(r"(?<!\w)(?:футболк|рубашк|кофт|поло\s|велосипед|модельк|игрушк)", re.I)


def is_car(query: str) -> bool:
    """Ищут машину: у неё цену делает год."""
    return bool(tokens(query) & CAR_WORDS) and not _CAR_TOYS.search(query)


# «Lenovo IdeaPad» и «HP Pavilion» это ноутбук, «DeLonghi Magnifica» кофемашина, хоть слова этого в названии и нет
_KNOWN = {"laptop": re.compile(r"(?<!\w)(?:ideapad|thinkpad|thinkbook|yoga|legion(?!\s+(?:go|tower|phone))|loq|elitebook|probook|pavilion|victus|zbook|vivobook|zenbook|expertbook|aspire|latitude|inspiron|vostro)(?!\w)"),
          "ekspres": re.compile(r"(?<!\w)(?:magnifica|dinamica|eletta|primadonna|dedica|specialista|rivelia|autentica|e[cs]am\s?\d*)(?!\w)")}
_PIECE = re.compile(r"(?<!\w)(?:modul|moduł|obudowa|płytka|uchwyt|zbiornik|pojemnik|cz[eę][sś][cć]|док|dock|корпус|матрица|петли|шлейф)(?!\w)")
_GALAXY_S = re.compile(r"s2\d")  # у S8, S9 и S10 тёзки: пылесосы, наушники, часы


def _implied(word: str, words: list[str], norm: str) -> bool:
    """Слова запроса в названии нет, но и так ясно, что это оно: «S23 Ultra» без «Samsung»."""
    if rx := _KNOWN.get(word):
        return len(words) > 1 and bool(rx.search(norm)) and not _PIECE.search(norm)
    return word == "samsung" and any(_GALAXY_S.fullmatch(w) and re.search(rf"(?<!\w){w}(?!\w)", norm) for w in words)


# «wh-1000xm5», «wh 1000xm5», «wh1000xm5»
_CODES = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+|(?<!\w)[a-z]{1,4}\s?\d{3,4}[a-z]{1,3}\d?(?!\w)")


def _squeezed(query: str, norm: str) -> set[str]:
    """Куски кода, который в названии записан иначе: «WH-1000XM5», «WH1000XM5» и «WH 1000 XM 5»."""
    flat = norm.replace(" ", "")
    out: set[str] = set()
    for raw in _CODES.findall(query.lower()):
        code = re.sub(r"[\s-]", "", raw)
        if len(code) > 5 and re.search(r"[a-z]", code) and re.search(r"\d", code) and re.search(rf"{code}(?!\d)", flat):
            out.update(re.split(r"[\s-]", raw), (code,))
    return out


def title_has(title: str, query: str) -> bool:
    """Все слова запроса есть в заголовке. Число «13» не находится внутри «130», модель «a5» внутри «a54»."""
    query, asked = colors.split(query)  # цвет в заголовке пишут не все: без него подходит, с другим нет
    if not colors.fits(title, asked):
        return False
    norm = norm_text(title)
    words = norm_text(query).split()
    coded = _squeezed(query, norm) if re.search(r"\d", query) else set()
    for word in words:
        if word in coded:
            continue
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
        # «Akku-Schrauber» и «akkuschrauber»; короткие слова так искать нельзя, найдутся на стыке чужих
        elif not (word_rx(word).search(norm) or (len(word) > 9 and word.isascii() and word in norm.replace(" ", ""))
                  or _implied(word, words, norm)):
            return False
    return True


# Слова ищем с начала слова: иначе «нов» находится в «Новосибирске» и «обновлении», «new» в «renewed».
_USED = re.compile(
    r"(?<!\w)(?:used|не\s*нов|почти\s+нов|not\s+new|практически\s+нов|состояни\w*\s+(?:почти\s+)?нов(?:ого|ой)|нов(?:ое|ом)\s+состояни|almost\s+new|б/у|бу(?!\w)|б\.у|бывш|gebraucht|usado|używan|d['’]\s?occasion|usato|second[\s-]?hand|ishlatilgan"
    r"|қолданыл|колдонулг|refurb|renewed|восстанов|как\s*нов|wie\s*neu|like\s*new|neuwertig"
    # узбекское «как новый» и «идеальное состояние» пишут про б/у; «b/u» латиницей и «ишлатилган» кириллицей
    r"|yangidek|yangiday|янгидек|ideal\s+holat|идеальн\w*\s+состоя|b/u(?!\w)|ишлатилган)|中古|중고", re.I)
# латинские слова только целиком: «New Balance», «New York», «Neutrogena», «news» это не состояние
_NEW = re.compile(
    r"(?<!\w)(?:нов(?!осиб|огод|город|оросс|окузн|очерк|ый\s+уренг)|запечат|yangi(?!yo|yu|obod|bozor|hayot|ariq|qo|yer)|янги(?!йул|обод|ҳаёт|хаёт)|жаңа|жаңы"
    r"|(?:new(?!\s+(?:balance|york|era|age|look|zealand|jersey|delhi|orleans))|neu(?:e[nrms]?)?|nuev[oa]s?|novo"
    r"|now[yae]|nouveau|nouvelle|neuf|neuve|nuov[oa]|sealed|unused)(?!\w))|未使用|새상품", re.I)


# новое тут не сам товар: «iPhone 13 новый экран», «Новая батарея, iPhone 13», «новые цены»
_NEW_THING = re.compile(r"(?<!\w)(?:нов\w*|new|yangi)\s+(?:оригинальн\w+\s+|родн\w+\s+)?(?:(?P<never>цен\w*|год\w*|поступлени\w*|прайс\w*|price\w*)"
                        r"|(?:батаре|акб|аккум|экран|диспле|чехол|чехл|стекл|корпус|зарядк|резин|шин[аы]|ремеш|ремн|ремень|коробк|двигател|мотор|наушник|джойстик|геймпад|пульт|кабел|блок\s+пит|battery|batare|bateri|akb|akk?um|ekran|displ|korpus|quloqchin|joysti|chexol|headphone|earphone|charger|controller|screen|case)\w*)", re.I)
_SELLS = re.compile(r"(?<!\w)(?:прода\w*|срочно|sotiladi)(?!\w)", re.I)


def _not_about(title: str) -> str:
    """Название без «новых» мелочей: чехол в подарок ещё не делает новым телефон."""
    def cut(m: re.Match[str]) -> str:
        ahead, after = _SELLS.sub("", title[:m.start()]).strip(" ,.!"), title[m.end():]
        extra = m["never"] or ahead or re.match(r"\s*(?:[,.;!+]|в\s+подарок|в\s+комплекте)", after)
        return " " if extra else m[0]  # «Новый чехол iPhone 13»: продают сам чехол
    return _NEW_THING.sub(cut, title)


def condition_kind(condition: str, title: str = "") -> str:
    """Состояние в одном виде для фильтра: `new`, `used` или пусто, если площадка молчит."""
    for text in (condition, title):
        if not (text or "").strip():
            continue
        if _USED.search(text):  # «не новый», «как новый» и «used like new» это б/у
            return "used"
        if _NEW.search(_not_about(text)):
            return "new"
    return ""


def published_slack(value: str) -> float:
    """На сколько секунд дата с площадки неточна: одна дата без времени это весь день, время без пояса это чужие часы."""
    text = (value or "").strip()
    if re.fullmatch(r"\d{4}-\d\d-\d\d(?:T00:00:00(?:[+-]\d\d:?\d\d|Z)?)?", text):
        return 86400.0
    return 43200.0 if re.fullmatch(r"\d{4}-\d\d-\d\d[T ][\d:.]+", text) else 0.0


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
