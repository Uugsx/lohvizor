"""Живое сравнение цен по площадкам: один запрос, все рынки, лучшие связки."""
from __future__ import annotations

import functools
import itertools
import re
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from typing import Any

from . import (
    auto,
    cities,
    colors,
    consoles,
    dup,
    editions,
    flags,
    flip,
    goods,
    hardware,
    match,
    routes,
    sites,
    sources,
)
from .analysis import listing_dict, median
from .config import Config
from .db import Db, fresh_since
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import CAR_WORDS, condition_kind, is_car, norm_text, one_name, title_has, word_rx
from .relay import Relay
from .sources.olx import SITES as OLX_SITES

LIMIT = 50
CITY_LIMIT = 200   # город отбираем сами: берём больше, чтобы хоть что-то осталось
AVITO_LIMIT = 300  # больше шести страниц Avito не листаем
DEEP_LIMIT = 400   # OLX листаем дальше, пока подходящих мало: среди «iphone 16» почти все Pro
PAGES = 4          # и остальные площадки: столько страниц, если подходящих мало
ENOUGH = 80        # столько подходящих хватает для обычной цены и выбора: дальше не листаем
DEEP_SECONDS = 40  # но не дольше этого: площадку ждут остальные. На медленной сети за 25 с успевали одну-две страницы из шести
SHOW = 80          # сколько дешёвых объявлений отдаём с площадки: страница фильтрует их сама
SHOP_FRESH = 86400  # старее суток цены магазина не показываем
CAR_FLOOR = 40000  # руб.: дешевле машин на ходу не бывает, это запчасть или цена «от балды»
MIN_SAMPLE = 3     # меньше объявлений: связку не считаем, это не рынок
OUTLIER = 0.4      # дешевле 40% опорной цены: аксессуар, запчасть или приманка
MARKET_GAP = 0.25  # вчетверо дешевле других стран: это уже другой товар, а не выгода
ABSURD = 10        # вдесятеро дороже самой дешёвой площадки: сайт отдал не цену
CEILING = 3        # втрое дороже обычного: комплект, опечатка или другой товар
COPY_SPREAD = 3.0  # во сколько раз копия дешевле обычной цены: ниже этой границы — уже другой товар
COPY_SHARE = 0.6   # дешевле этой доли дорогой половины: копия
COPY_MIN = 2       # сколько копий должно быть, чтобы верить, что это правда копии
TOO_GOOD = 1.0     # маржа от 100% почти всегда значит, что сравнили разные товары
ACCESSORIES = ("макет", "амбушюр", "чехол", "чехл", "стекло", "запчаст", "дисплей", "шлейф", "копия", "ремонт", "коробка от",
               "etui", "szkło", "hülle", "schutz", "case", "cover", "husa", "folie",
               "capa", "pelicula", "калъф", "протектор", "backcover", "defekt", "uszkodzon", "funda", "coque", "custodia", "hoesje", "skal", "deksel", "tok ", "maska", "obal", "baterija", "οθόνη",
               "bontott", "ケース", "フィルム", "케이스", "كفر", "جراب", "ốp lưng", "for parts", "disc drive only", "disk drive only", "i buy", "we buy",
               "cash for", "аккаунт", "подписк", "аренд", "прокат", "сдаю ", "сдам ", "сдает", "сдаёт", "сдаем", "сдаём",
               "аналог ", "совместим", "для кукол", "кукольн", "для куклы",
               "инвалидн", "чохол", "чохл", "запчастин", "keysi", "правый наушник", "левый наушник", "правый или левый", "дача", "dacha", "ijara", "посуточно",  # жильё, где приставка входит в удобства
               # OLX.uz: узбекская латиница и русские слова латиницей
               "chexol", "g'ilof", "gʻilof", "g‘ilof", "steklo", "zapchast", "displey",
               # сломанный «на запчасти»: цена не про рабочий товар и тянет обычную цену вниз
               "донор", "не включается", "bastler", "kaputt", "na części", "na czesci", "pièces", "pieces",
               "ricambi", "onderdelen", "kapot", "broken", "rotto", "cassé", "za části", "за части",
               "na díly", "pentru piese", "alkatrész", "para peças", "para piezas", "para repuesto", "varaosiksi", "til reservedel", "reservdelar",
               "ecran original", "left side", "right side", "left earbud", "right earbud", "left ear", "right ear", "replacement earbud", "lewa ", "prawa ", "seul fonctionne",
               "boîtier airpods", "høyre ørep", "venstre ørep", "oikea kuuloke", "vasen kuuloke", "1:1", "1 в 1", "люкс копия", "model compatibil", "display ecran", "original lcd", "logic board", "headless", "液晶パネル", "ジャンク", "էկրան", "ανταλλακτικ",
               # чехлы и стёкла, которыми забита выдача Греции, Грузии, Чехии, Финляндии, Дании
               "θήκη", "θήκες", "ქეის", "დამცავ", "kryt", "kuori ", "kuoret", "takakuori", "suojakuor", "suojakotel", "panssarilas", "näytönsuoj", "kotelo",
               "beskyttelse", "panserglas", "skærmbesk", "skjermbesk", "skärmskydd", "tvrzen", "ochrann", "каишк", "докинг", "handytasche", "karabinhage",
               "ქირავდ", "օրավարձ", "προστατευτικ", "скло дисплея", "hot wheels", "hotwheels", "playmobil", "staubsaugerbeutel")
# латинского «display» в списке нет: на европейских площадках так пишут про сам товар («Retina Display»),
# а экран на замену там почти всегда «Display für iPhone 13», это ловит made_for
# не продажа: «куплю» и «ищу» (цена тут желание покупателя), муляж и подделка
NOT_FOR_SALE = ("wanted", "busco ", "recherche ", "odkup", "prednaročil", "sell your", "we buy ", "ankauf", "skup ", "შევიძენ", "ჩავიბარებ", "куплю", "скупка", "скупаю", "покупаю", "выкуп", "ищу ", "сниму ", "sotib olaman", "sotib olamiz", "kupię",
                "szukam", "suche ", "compro ", "achète", "hledám", "zoek ", "söker", "kjøper", "køber",
                "муляж", "реплика", "дубликат", "dummy", "fake", "replica",
                # Craigslist и Kijiji: «WTB»; узбекская кириллица и казахский: «куплю». «looking for» не берём: «looking for quick sale»
                "wtb ", "want to buy", "сотиб оламан", "сатып аламын", "сатып алам ")

FEW = 10           # подходящих меньше: спрашиваем площадку ещё раз, марку пишем латиницей
AGAIN = 3          # сек: пауза перед повтором, если соединение с площадкой не открылось
_NO_LINE = re.compile(r"curl: \(7\)|Failed to connect")
DEADLINE = 90      # сек: дольше не ждём площадку, показываем то, что уже пришло. Три попытки по 25 с должны улечься


RENT = ("аренд", "прокат", "сдаю", "сдам", "сдает", "сдаёт", "сдаем", "сдаём", "ijara", "посуточно")
_ALPHABET = re.compile(r"[a-zа-яёα-ωà-ÿąćęłńśźżăâîșț]", re.I)


# короткие слова только целиком: «capa» нашлось бы в «capacity», «cover» в «CoverPro», «case» в «casement»
_SHORT = {"case", "cover", "capa", "funda", "coque", "skal", "etui"}
_ENDING = r"(?:s|r|n|er|en|et|erne|ene|i|y|a|ami|ą|ę|u)?(?!\w)"


def _word_rx(word: str) -> str:
    body = re.escape(word.strip())
    if word in _SHORT:
        return rf"(?<!\w){body}{_ENDING}"
    if word == "1:1":
        return r"(?<![\d:])1:1(?![.,:\d])"  # «50mm 1:1.8» это светосила объектива
    if not _ALPHABET.match(word):
        return body  # японский, корейский, арабский: там слова пишут слитно
    return rf"(?<!\w){body}" + (r"(?!\w)" if word.endswith(" ") else "")


_TWIN = (("дисплей", "экран"), ("шин", "резин"), ("чехол", "чехл"))


def _wide(query: str) -> str:
    """Ищут дисплей: «Экран iPhone 13» тоже он, а не посторонняя деталь."""
    return query + "".join(f" {b if a in query else a}" for a, b in _TWIN if (a in query) != (b in query))


@functools.lru_cache(maxsize=256)
def _accessory_rx(query: str) -> re.Pattern[str] | None:
    """Слова аксессуаров с начала слова: «obal» не должен находиться в «Global version», «case» в «showcase»."""
    query = _wide(query)
    rent = any(w in query for w in RENT)  # ищут аренду: тогда «сдаю» и «аренда» это и есть товар
    parts = [_word_rx(w) for w in ACCESSORIES if w.strip() not in query and not (rent and w.strip() in RENT)]  # ищут сам чехол: такие не отбрасываем
    if not re.search(r"h[üu]lle|cover|etui|kotelo|kuori", query):
        parts.append(r"(?<!\w)[^\W\d]{3,}(?:h[üu]llen?|(?<!dis)(?<!re)covers?|kotelo\w*|kuor[ie]\w*)(?!\w)")  # «Handyhülle», «Beskyttelsescover»
    return re.compile("|".join(parts), re.I) if parts else None


_NOT_FOR_SALE = re.compile("|".join(map(_word_rx, NOT_FOR_SALE)), re.I)
# «не реплика», «ищу покупателя»: слово то же, а товар продают
_STILL_SALE = re.compile(r"(?<!\w)(?:не|без|not|no)\s+(?:муляж|реплик|дубликат|dummy|fake|replica)\w*"
                         r"|(?<!\w)ищу\s+(?:\w+\s+)?(?:покупател|хозяи|владельц)\w*", re.I)

# эти слова бывают и про сам телефон («аккумулятор 89%», «камера отличная», «с коробкой»),
# поэтому деталь это только «Плата iPhone 13» либо «iPhone 13 аккумулятор» без продолжения
_PART_WORDS = {"մարտկոց(?!ով)": "", "აკუმულატორ(?!ზე|იან)": "", "μπαταρί": "", "коробк": "", "акк?умулятор(?!н)": "", "акб": "", "батаре": "", "плат[аы]": "phone", "крышк": "", "камер": "phone",
               "ремеш": "", "бампер": "", "фар[аыу]": "car", "диски?": "car", "шин[аы]": "car", "резин": "car", "капот": "car",
               "двигател": "car", "коврик": "car", "установк": "before", "монтаж": "before", "заправк": "before", "чистк": "before",
               "кейс": "", "футляр": "", "зарядк": "", "зарядн": "", "пл[её]нк": "", "держател": "", "насад": "",
               "кабел": "", "провод(?!н)": "", "наклейк": "", "накладк": "", "подставк": "", "хаб(?!\\w)": "", "лоток": "", "(?:сим|sim)\\W?лоток": "",
               "корпус": "phone", "динамик": "phone", "модул": "phone", "(?:face|touch)\\s?id\\s+модул": "phone", "клав[иі]атур": "phone", "матриц": "phone", "экран": "phone", "кнопк": "phone",
               "кришк": "", "плівк": "", "тримач": "", "ремінец": "", "кл[іе]тк": "camera",
               "щ[іе]тк": "vacuum", "турбощ": "vacuum", "валик": "vacuum", "ф[иі]льтр": "vacuum", "труб": "vacuum", "контейнер": "vacuum", "адаптер": "vacuum", "мотор": "car",
               "курок": "vacuum", "кноп[к]": "vacuum", "клавиш": "vacuum", "блок\\s+(?:питани|живленн)": "vacuum", "док-?станц": "vacuum", "колб": "vacuum", "електронасад": "vacuum",
               "решетк": "car", "спойлер": "car", "молдинг": "car", "полик": "car", "фонар": "car", "датчик": "car", "катушк": "car", "подкрыл": "car", "колодк": "car",
               "привод": "car", "накидк": "car", "заглушк": "car", "ноускат": "car", "крес(?:ел|л)": "car", "аммортизатор": "car", "порог": "car", "брызговик": "car",
               "двер[ьи]": "car", "генератор": "car", "радиатор": "car", "глушител": "car", "магнитол": "car", "стартер": "car", "зеркал": "car", "сидень": "car",
               "руль": "car", "багажник": "car", "крыл[оь]": "car", "амортизатор": "car", "карбюратор": "car", "лобов": "car"}
_PART_AFTER = re.compile(r"\s*(?:(?:оригинал\w*|нов\w+|задн\w+|пуст\w+|original|в\s+наличии|есть\s+в\s+наличии)\s*)*[.!]*$", re.I)
_SERVICE = re.compile(r"установк|монтаж|заправк|чистк")  # «Кондиционер, установка» это про сам кондиционер
_PHONE = re.compile(r"(?<!\w)(?:iphone|ipad|macbook|samsung|xiaomi|pixel|realme|honor|huawei|poco|airpods|watch|playstation|xbox|laptop|thinkpad|lenovo|asus|acer|dell|hp|msi)(?!\w)")


_CAMERA = re.compile(r"(?<!\w)(?:canon|nikon|sony|fujifilm|lumix|gopro)(?!\w)")
_VACUUM = re.compile(r"(?<!\w)(?:dyson|vacuum)(?!\w)")
_BRUSH = re.compile(r"щ[іе]тк|турбощ|валик|ф[иі]льтр|труб|контейнер|адаптер|курок|кнопк|клавиш|блок\s+(?:питани|живленн)|док-?станц|колб|електронасад|акк?умулятор|батаре|держател|тримач")
_OPENS = re.compile(r"\W*(?:\w+\W+)?$")  # «HEPA фільтр …»: деталь названа первым или вторым словом
_STYLER = re.compile(r"(?<!\w)(?:airwrap|supersonic|corrale|стайлер\w*|фен)(?!\w)")
_FOR = {"для", "for", "под", "на", "für", "pour", "para", "per", "do", "до", "voor", "за", "για", "til", "till", "för", "pentru"}
# «для пилососа Dyson V11»: между «для» и моделью стоит, что это за вещь
_GENUS = re.compile(r"п[иы]л[еио]сос\w*|телефон\w*|смартфон\w*|фотоапп?арат\w*|камер\w*|приставк\w*|планшет\w*|ноутбук\w*|часов|наушник\w*|автомобил\w*|авто|машин\w*|шурупов[её]рт\w*|телев[иі]зор\w*")


_EXTRA = re.compile("|".join([re.escape(w.strip()) for w in ACCESSORIES] + list(_PART_WORDS)) + r"|(?<!\w)(?:для|под|for|für)(?!\w)")


def made_for(title: str, query: str) -> bool:
    """«Насадка для Dyson Airwrap», «Ремешок для Apple Watch»: перед товаром из запроса стоит «для»."""
    first = norm_text(query).split()[:1]
    if not first:
        return False
    words = re.findall(r"\w+", title.lower().replace("ё", "е"))
    if not _FOR.intersection(words[1:]) and "uchun" not in words and "от" not in words:
        return False  # нет ни «для», ни «for»: дальше не смотрим, это половина времени сравнения
    if not _EXTRA.search(query.lower()):  # «dyson пылесос» и «пылесос dyson»: порядок слов в запросе не важен
        first = [w for w in norm_text(query).split() if len(w) > 2 and w.isalpha()] or first
    at = next((i for i, w in enumerate(words) if (n := norm_text(w).split()[:1]) and any(word_rx(f).fullmatch(n[0]) for f in first)), -1)
    if at >= 0 and "uchun" in words[at + 1:]:  # по-узбекски «для» стоит после: «Dyson uchun nasadka»
        return True
    if at > 2 and words[at - 2] in _FOR and not hardware.asked(query) and _GENUS.fullmatch(words[at - 1]):
        return True
    if at > 0 and words[at - 1] == "от" and is_car(query):
        return True  # «Двигатель от Camry 70»; «смартфон от Samsung» сюда не относится
    return at > 1 and words[at - 1] in _FOR  # «для» в самом начале («Для iPhone 13 …») не считаем


# «iPhone 13 + чехол», «mit Hülle», «со стеклом и чехлом»: чехол в придачу к телефону;
# «без ремонта», «не ремонтировался»: про сам телефон. Такие слова аксессуаром не считаем
_BUNDLED = re.compile(r"(?:(?:\+|&|(?<!\w)(?:и|с|со|без|не|та|з|із|i|z|ze|oraz|mit|inkl|incl|with|and|und|ohne|kein\w*|no|plus|nicht|not|nie|pas|non|niet|в\s+комплекте))"
                      r"[\s.,:]*"
                      # «+ 2 Hüllen», «med MagSafe-deksel», «med blått skal»: между ними число или одно слово
                      r"|(?:\+|&)\s*\d\s+|(?<!\w)(?:mit|med|with|avec|con|com|met)\s+(?:\d\s+)?(?:[^\W\d][\w]*[\s-]+)?)$")
_LISTED = re.compile(r"\w*\s*[,/&+]\s*(?:[^\W\d]\w*\s+)?$")  # «+ Hülle, Folie»: перечисление после чехла в придачу
_FIRST = re.compile(r"^\W*(?:original\w*\s+|oryginaln\w+\s+)?(?:display|wy[śs]wietlacz|ekran|ecran|écran|bildschirm|sk[äæj]rm|skjerm|näyttö|obrazovka|pantalla|schermo)(?!\w)")
_AFTER = re.compile(r"^\w*[\s,]*(?:в\s+подарок|подарок|бесплатно|в\s+комплекте|цел|без\s+цара|не\s+бит|не\s+разбит"
                    r"|(?:\w+\s+)?(?:треснут|треснул|разбит|лопнут|поцарапа|бит(?:ое|ый|ая)(?!\w)|с\s+трещин|в\s+трещин)"
                    r"|付|ok(?!\w)|intakt|gratis|free|inclusive|included|dazu)")


@functools.lru_cache(maxsize=256)
def _part_rx(query: str) -> re.Pattern[str] | None:
    query = _wide(query)
    norm = norm_text(query)
    about = {"": True, "before": True, "phone": bool(_PHONE.search(norm)), "car": is_car(query), "camera": bool(_CAMERA.search(norm)), "vacuum": bool(_VACUUM.search(norm))}
    stems = [stem for stem, only in _PART_WORDS.items() if about[only] and not re.search(rf"(?<!\w){stem}", query)]
    return re.compile(rf"(?<!\w)(?:{'|'.join(stems)})\w*", re.I) if norm and stems else None


def _spare(low: str, query: str) -> bool:
    """«Плата iPhone 13», «Задняя крышка iPhone 13», «iPhone 13 аккумулятор»: деталь, а не сам товар."""
    rx = _part_rx(query)
    if not rx or not (parts := list(rx.finditer(low))):
        return False
    norm = norm_text(query).split()
    model = [w for w in re.finditer(r"[^\W_]+", low) if any(word_rx(n).fullmatch(t) for t in norm_text(w[0]).split() for n in norm)]
    if not model:
        return False
    vacuum = _VACUUM.search(" ".join(norm)) and not re.search(r"(?<!\w)п[иы]л[еио]сос(?!\w)", low) and not _STYLER.search(low)
    for m in parts:
        if _BUNDLED.search(low[max(0, m.start() - 16):m.start()]):
            continue  # «iPhone 13 с коробкой»
        if re.match(r"\W*\d{2,3}\s*(?:%|проц)", low[m.end():]):
            continue  # «акб 89%»: это про сам телефон
        if vacuum and _BRUSH.match(m[0]) and (_OPENS.match(low[:m.start()]) or (m.start() >= model[-1].end() and not re.search(r"[,+&]", low[model[-1].end():m.start()]))):
            return True  # «Dyson V11 щітка роликова»: сам пылесос так не называют
        if m.start() < 3 and re.match(r"кл[іе]тк", m[0]):
            return True  # «Клетка Puluz для Sony FX3, Canon R5 R6»: перечислены камеры, а не комплект
        if m.end() <= model[0].start():
            # «Коробка, чек, iPhone 13»: перечислили комплект
            return not re.search(r"[,+&]|(?<!\w)(?:и|с|есть)(?!\w)", low[m.end():model[0].start()])
        if m.start() >= model[-1].end() and not _SERVICE.match(m[0]) and not low[model[-1].end():m.start()].strip() and _PART_AFTER.match(low[m.end():]):
            return True
    return False


# в объявлении чехла не пишут память и состояние телефона
_DETAILS = re.compile(r"\d\s*(?:гб|gb|тб|tb)(?!\w)|(?<!\w)б/у(?!\w)", re.I)


_SERVICE_LOT = re.compile(r"^\W*(замен|ремонт|переклейк|прошивк|разблокировк|диагностик|шнурк|стельк|подошв)\w*\s", re.I)
_FOR_BIKE = re.compile(r"^\W*велосипедн\w+\s+(\w{3,})", re.I)


_ALONG = re.compile(r"[+&]|(?<!\w)(?:mit|med|with|avec|con|com|met|inkl\w*|incl\w*|och|og|und|и|с|со|та|з|oraz|με|και)(?!\w)|(?<!\w)w/", re.I)
# в придачу кладут чехол и стекло; «for parts», «на прокат» и «ремонт» после плюса это уже о самом товаре
_WRAP = re.compile(r"ч[еио]х|стекл|скло|chexol|g.ilof|steklo|\w*case|\w*cover|\w*etui|\w*h[üu]lle|husa|folie|capa|pelicula|funda|coque|custodia|hoesje|skal|\w*deksel|θήκ|\w*kotelo|\w*kuor|szkło|\w*schutz|протектор|panserglas|калъф|ケース|kryt")
_ONLY = re.compile(r"(?<!\w)(?:only|kun|nur|tylko|только|лише|solo|sólo|seul\w*|endast|bare|csak)(?!\w)", re.I)
_METAL = re.compile(r"(?:alumini?um|alu|steel|titanium|ceramic|mm|gold|silver|midnight|starlight|graphite)\s*$", re.I)
_HANDSET = re.compile(r"iphone|айфон|ipad|айпад|samsung|самсунг|galaxy|xiaomi|redmi|редми|honor|huawei|realme|poco|pixel|macbook|макбук|watch")


def _named(low: str, query: str) -> int:
    """Где в названии кончается товар из запроса. -1, если оно начинается не с него."""
    norm = [w for w in norm_text(query).split() if len(w) > 1]
    words = [w for w in re.finditer(r"[^\W_]+", low) if any(word_rx(n).fullmatch(t) for t in norm_text(w[0]).split() for n in norm)]
    if not norm or not words or len(re.findall(r"\w+", low[:words[0].start()])) > 2:
        return -1
    return words[min(len(norm), len(words)) - 1].end()


def _along(between: str) -> bool:
    """Чехол назван после товара и через «+», «mit», «и»: он идёт в придачу. Другая модель по дороге значит, что это чехол к обеим."""
    return bool(_ALONG.search(between)) and len(between) < 70 and not re.search(r"iphone|айфон|galaxy|(?<!\w)1\d(?!\s?(?:гб|gb|\w))", between)


def accessory(title: str, query: str) -> bool:
    """Чехол, стекло, запчасть к товару из запроса, если запрос не про них самих."""
    low = title.lower()
    rx = _accessory_rx(query.lower())
    named = _named(low, query)
    extra = -1  # где кончилось последнее слово «в придачу»
    for m in rx.finditer(low) if rx else ():
        if (_BUNDLED.search(low[max(0, m.start() - 32):m.start()]) or _AFTER.match(low[m.end():m.end() + 30])
                or (extra >= 0 and _LISTED.fullmatch(low[extra:m.start()]))):
            extra = m.end()
            continue  # чехол в придачу или «без ремонта»: объявление про сам товар
        if named >= 0 and m.start() > named and _WRAP.match(m[0]) and _along(low[named:m.start()]) and not _ONLY.search(low):
            extra = m.end()
            continue  # «Kindle 16Gb + фирменный смарт чехол», «Galaxy S23 mit OVP und Spigen Hülle»
        if m[0] == "case" and "watch" in query.lower() and _METAL.search(low[:m.start()]):
            continue  # «Midnight Aluminium Case»: корпус самих часов
        if m[0].startswith(("дисплей", "οθόνη")) and not _HANDSET.search(query.lower()):
            continue  # «LED дисплей» у стиральной машины, «οθόνη» у монитора: это о самом товаре
        if re.search(r", (?:защитн\w+ )?$", low[:m.start()]) and (low.count(",", 0, m.start()) > 2 or _DETAILS.search(low[:m.start()])):
            continue  # Lalafo: «iPhone 13, Б/у, 128 ГБ, Белый, Чехол»: комплект перечислен через запятую
        return True
    if (screen := _FIRST.match(low)) and not _FIRST.match(query.lower()) and not re.match(r"\W*\d+\s*(?:%|hz|гц)", low[screen.end():]):
        return True  # «Display iPhone 13», «Wyświetlacz LCD do iPhone 13»: экран на замену
    if (work := _SERVICE_LOT.match(low)) and not re.search(rf"(?<!\w){work[1][:5]}", query):
        return True  # «Замена стекла iPhone 13», «Шнурки Nike»
    if (kind := _FOR_BIKE.match(low)) and "велосипед" in query and "велосипед" not in low[kind.end():] and not re.search(rf"(?<!\w){kind[1][:4]}", query):
        return True  # «Велосипедный шлем» это не велосипед
    if _WRECK.search(low) and not _WRECK.search(query):  # «Nexia 3 на разборку»
        return True
    return made_for(title, query) or _spare(low, query.lower())


_GIFTED = re.compile(r"^\w*[\s,]*(?:(?:в|как)\s+подарок|подарок|бесплатно|в\s+комплекте|sovg)", re.I)


def _only_extra(title: str, query: str) -> bool:
    """Ищут чехол, а продают «iPhone 13 + чехол в подарок»: цена тут телефона."""
    low, asked = title.lower(), _wide(query.lower())
    words = [_word_rx(w) for w in ACCESSORIES if w.strip() in asked] + [rf"(?<!\w){w}" for w in _PART_WORDS if re.search(rf"(?<!\w){w}", asked)]
    if not words or not (rx := re.compile("|".join(words))).search(asked) or _BUNDLED.search(asked[:rx.search(asked).start()]):  # type: ignore[union-attr]
        return False
    hits = list(rx.finditer(low))
    rest = {w for w in norm_text(rx.sub(" ", asked)).split() if len(w) > 2}
    model = next((m.start() for m in re.finditer(r"[^\W_]+", low) if rest & set(norm_text(m[0]).split())), None)
    return bool(hits) and model is not None and all(m.start() > model and (_BUNDLED.search(low[max(0, m.start() - 16):m.start()])
                                                                            or _GIFTED.match(low[m.end():m.end() + 30])) for m in hits)


# в объявлении «в рассрочку» часто стоит месячный платёж; «можно в рассрочку» это обычная цена
_CREDIT = re.compile(r"(?<!\w)(?:в\s+(?:рассрочк|кредит)\w*|muddatli\s+to\w+ga)", re.I)
_CASH_TOO = re.compile(r",\s*в\s+рассрочку\s*(?:,|$)|(?<!\w)(?:можно|возможн\w*|есть|или|налич\w*|также|доступн\w*|без|не)(?!\w)|[/+]", re.I)
_WRECK = re.compile(r"(?<!\w)(?:авто)?разбор(?:к\w*|е|у)?(?!\w)", re.I)


def _monthly(title: str) -> bool:
    return bool(_CREDIT.search(title)) and not _CASH_TOO.search(title)


def for_sale(title: str) -> bool:
    """Объявление продаёт товар, а не ищет его и не продаёт муляж."""
    return not _NOT_FOR_SALE.search(_STILL_SALE.sub(" ", title))


def junk(title: str, query: str = "") -> bool:
    """Не продажа самого товара: «куплю», муляж, чехол, «на запчасти». Для пар перепродажи."""
    return not for_sale(title.lower()) or accessory(title.lower(), (query or "").lower())


# «Скутер, обмен на iPhone 16»: продают скутер. «Обмен» в начале или после модели это сам товар
_SWAP = re.compile(r"(?<!\w)(?:обмен|обмін|меняю|[ao]bmen|almash|zam(?:iana|ieni\w*)?(?!\w))", re.I)


def swapped_for(title: str, query: str) -> bool:
    """Модель из запроса названа только как желаемый обмен."""
    swap = _SWAP.search(title)
    if not swap or len(norm_text(title[:swap.start()]).split()) < 2:
        return False
    before = norm_text(title[:swap.start()])
    return not any(word in before for word in norm_text(query).split() if word.isalpha())


# «iPhone 15 Pro + AirPods»: продают телефон, наушники тут в подарок
_MAIN = re.compile(r"(?<!\w)(?:iphone|айфон|ipad|macbook|макбук|galaxy\s+[saz]\d+|playstation|ps5|xbox)(?!\w)", re.I)


def _gift(title: str, query: str) -> bool:
    main = _MAIN.search(title)
    if not main or _MAIN.search(query):
        return False
    found = [m for w in query.split() if len(w) > 2 and (m := re.search(re.escape(w), title, re.I))]
    first = min(found, key=lambda m: m.start()) if found else None
    if first and "airpods" in query.lower() and re.fullmatch(r"\s*", title[main.end():first.start()]):
        return False  # «наушники Apple iPhone Airpods Pro»
    if first and first.start() < main.end():
        return False  # ищут «s23», а главное тут и есть «Galaxy S23»
    before = re.findall(r"\w+", title[:main.start()].lower())
    return bool(first and first.start() > main.start() and not (before and before[-1] in _FOR))


def stopped(title: str, stop: list[str]) -> bool:
    """Стоп-слово есть в названии. Короткое («pro», «max») только целиком: в «Promo» его нет."""
    texts = title.lower(), norm_text(title)
    for word in stop:
        for text, w in zip(texts, (word.lower().strip(), norm_text(word)), strict=True):
            if w and (re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) if len(w) < 5 and w.isalnum() else w in text):
                return True
    return False


# «от 2015» в конце запроса: год не раньше. Ровные 2000 это цена
_YEAR_FROM = re.compile(r"\s+(?:от|from|с)\s+((?:19[89]\d|20[0-3]\d)(?<!00))(?:\s*(?:г\.?|года?))?(?!\w)", re.I)
_YEAR = re.compile(r"(?<![\d.,])(?:19[89]\d|20[0-3]\d)(?!\d|\s?(?:сум|руб|₽|\$|€))")


_Y = r"((?:19[89]|20[0-3])\d)"
_END_YEAR = r"(?:\s*(?:гг?\.?|год\w*))?\s*$"
_YEAR_SPAN = re.compile(rf"\s+(?:с\s+|от\s+)?{_Y}\s*(?:[-–—]|до|по)\s*{_Y}{_END_YEAR}", re.I)
_YEAR_PLUS = re.compile(rf"\s+(?:{_Y}\s*\+|(?:не\s+старше|(?<!не\s)новее|начиная\s+с)\s+{_Y}){_END_YEAR}", re.I)
_YEAR_TILL = re.compile(rf"\s+(?:не\s+новее\s+{_Y}{_END_YEAR}|(?:до|старше)\s+{_Y}\s*(?:г\.?|год\w*)\s*$)", re.I)
_YEAR_ONE = re.compile(rf"\s+{_Y}{_END_YEAR}", re.I)
_YEAR_SHORT = re.compile(r"(?<![\d.,])([012]\d)\s?-?\s?(?:год\w{0,2}|г\.?\s?в\.?)(?!\w)", re.I)  # «Cobalt 20 год»


_YEAR_BARE = re.compile(rf"\s+(?:до|по)\s+{_Y}\s*$", re.I)
_YEAR_HEAD = re.compile(rf"^((?:не\s+(?:старше|новее)|новее|старше|начиная\s+с|до|от|с)\s+{_Y}(?:\s*(?:г\.?|год\w*))?)\s+(\S.*)$", re.I)


def split_years(query: str) -> tuple[str, int, int]:
    """«cobalt 2018-2020» -> («cobalt», 2018, 2020). Нет границы: 0."""
    if (m := _YEAR_HEAD.match(query)) and is_car(m[3]):  # «до 2020 cobalt»
        query = f"{m[3]} {m[1]}"
    if (m := _YEAR_BARE.search(query)) and is_car(query[:m.start()]) and not _YEAR_SPAN.search(query):
        return query[:m.start()].strip(), 0, int(m[1])  # машина за 2020 рублей не бывает: это год
    if m := _YEAR_SPAN.search(query):
        return query[:m.start()].strip(), *sorted((int(m[1]), int(m[2])))  # type: ignore[return-value]
    if m := _YEAR_PLUS.search(query):
        return query[:m.start()].strip(), int(m[1] or m[2]), 0
    if m := _YEAR_TILL.search(query):
        return query[:m.start()].strip(), 0, int(m[1] or m[2])
    return (*split_year(query), 0)


def exact_year(query: str) -> tuple[str, int]:
    """«cobalt 2020»: год машины, а не часть названия."""
    m = _YEAR_ONE.search(query)
    return (query[:m.start()].strip(), int(m[1])) if m and is_car(query[:m.start()]) else (query, 0)


def title_years(title: str) -> list[int]:
    return [int(y) for y in _YEAR.findall(title)] or [2000 + int(y) for y in _YEAR_SHORT.findall(title)]


def made(item: Listing) -> int:
    """Год выпуска из отдельного поля площадки."""
    try:
        return int((item.raw or {}).get("year") or 0)
    except (TypeError, ValueError):
        return 0


_TRADE = re.compile(r"^\W*(?:обмен|меняю|обмін)\w*\s.*\S\s+на\s+\S", re.I)


def trade_only(title: str, query: str) -> bool:
    """«Обмен Nexia 3 на Cobalt»: не продают, а меняют. В поиске обмена такое как раз и нужно."""
    return bool(_TRADE.search(title)) and not _SWAP.search(query)


def split_year(query: str) -> tuple[str, int]:
    """«камри от 2015» -> («камри», 2015). Нет года: 0."""
    m = _YEAR_FROM.search(query)
    if not m or query[m.end():].strip():
        return query, 0
    return query[:m.start()].strip(), int(m[1])


# «s23», «a54» без бренда: это Galaxy, и «S23 Ultra» тут такой же чужой вариант
_BARE = re.compile(r"[sa]\d{2}(?!\w)")


def same_model(title: str, query: str) -> bool:
    """Все слова запроса есть, и модель та же: не «13 Pro Max» и не «130» вместо «13»."""
    if not norm_text(query) or not title_has(title, query):
        return False
    asked = match.generation(query)
    # «iphone 13» не должен мешаться с Pro Max: вариант в запросе требует точного равенства
    if asked or _BARE.match(norm_text(query)):
        extra = match.variant(title) ^ match.variant(query)
        if extra - {"digital"} or (extra and editions.foreign(title, query)):  # Digital по запросу «ps5» показываем
            return False
    return not asked or match.generation(title) in ("", asked)  # «iPhone 6 16gb» это не iPhone 16


_REDMI = re.compile(r"(?<!\w)(?:redmi|редми|poco|поко)(?=\W|\d|$)", re.I)
_XIAOMI = re.compile(r"xiaomi (?:note )?(\d{1,2})(?!\w)")


def _other_xiaomi(title: str, query: str) -> bool:
    """«Redmi 13» и «Xiaomi 13T» по запросу «xiaomi 13»: соседние линейки стоят в разы иначе."""
    if not (m := _XIAOMI.search(norm_text(query))):
        return False
    if _REDMI.search(title) and not _REDMI.search(query):
        return True
    return bool(re.search(rf"(?<!\d){m[1]}\s?[tcrsx](?!\w)", norm_text(title)))


_CODE = re.compile(r"(?<!\w)([a-z])(\d{1,2})(?!\d)")


def _fits_many(title: str, query: str) -> bool:
    """«Щетка Dyson v10 v11 v12», «Клетка для Canon R5, R6, R7»: три соседних модели подряд бывают у вещи к ним."""
    if (dyson := re.search(r"dyson v(\d+)(?!\w)", norm_text(query))) and not re.search(rf"(?<!s)v\s?{dyson[1]}(?!\d)", norm_text(title)):
        return True  # «Dyson V7 SV11»: SV11 это заводской номер V7
    asked = {m[1] for m in _CODE.finditer(norm_text(query))} - {"s", "a"}  # Galaxy магазины пишут списком
    if not asked or not (_VACUUM.search(norm_text(query)) or _CAMERA.search(norm_text(query))):
        return False
    found: dict[str, set[str]] = {}
    for m in _CODE.finditer(norm_text(title)):
        found.setdefault(m[1], set()).add(m[2])
    return any(len(found.get(letter, ())) > 2 for letter in asked)


_LITE = re.compile(r"(?<!\w)(?:lite|лайт)(?!\w)", re.I)
_MARK = {"mk1", "mk2", "mk3", "mk4"}


def _other_version(title: str, query: str) -> bool:
    """Соседняя версия: RTX 4070 Ti, ПК с такой картой, Switch Lite, Canon R6 Mark II."""
    if editions.foreign(title, query) or _other_xiaomi(title, query) or _fits_many(title, query) or hardware.other_size(title, query):
        return True
    if goods.chips(query):
        return goods.chips(title) != goods.chips(query) or (goods.whole(hardware.plain(title)) and not goods.whole(query))
    if "switch" in norm_text(query) and bool(_LITE.search(title)) != bool(_LITE.search(query)):
        return True
    return bool(re.search(r"\d", query)) and bool(_MARK & match.variant(title)) and not _MARK & match.variant(query)


_SERIES = re.compile(r"xbox\s+series\s+([xs])(?!\w)", re.I)


_ROOM_COUNT = re.compile(r"(?<!\d)(\d) комнатная")
_ROOM_IN = re.compile(r"(?<!\w)комнат[ау]\s+(?:в|во)(?!\w)", re.I)


def relevant(title: str, query: str, stop: list[str], accessories: bool = False, year: int = 0) -> bool:
    """year: год выпуска, если площадка отдаёт его отдельно от названия."""
    query, low_year, top_year = split_years(one_name(query))
    query, one = exact_year(query)
    if hardware.inside(title, query):
        return False  # «Ноутбук Core i5 / SSD 1TB»: SSD у него внутри
    title = hardware.respell(title, query)
    if not same_model(title, query):
        return False
    years = title_years(title) or ([year] if year else [])
    if one and one not in years:
        return False
    if years and (max(years) < low_year or (top_year and min(years) > top_year)):
        return False  # год не назван: не отбрасываем
    if (rooms := _ROOM_COUNT.search(norm_text(query))) and rooms[1] not in _ROOM_COUNT.findall(norm_text(title)):
        return False  # «2 комнатная»: двойка из адреса «дом 13/2» не считается
    if _ROOM_IN.search(title) and "квартира" in norm_text(query).split() and not _ROOM_IN.search(query):
        return False  # «Комната в 2-комнатной квартире» стоит в разы меньше
    if _other_version(title, query):
        return False
    if swapped_for(title, query) or _gift(title, query):
        return False
    if consoles.asked(query) and consoles.other_switch(title, query):
        return False
    if (xbox := _SERIES.search(query)) and not re.search(rf"s[eé]ries?\W*(?:[xs]\W+(?:xbox\W+s[eé]ries?\W*)?)?{xbox[1]}(?!\w)", title, re.I):
        return False  # «Xbox Series S, Hyper X Headset»: буква X тут от наушников
    low = title.lower()
    if stopped(title, stop) or not for_sale(low) or _monthly(title) or _only_extra(title, query):
        return False
    if accessories:
        return True
    if consoles.asked(query) and consoles.grade(title) == consoles.OTHER:
        return False  # «Gra PS5», «PS5 pultelis»: к приставке, а не она сама
    return not accessory(low, query)


def whole_car(query: str) -> bool:
    """Ищут саму машину: в запросе только марка, модель, поколение и год, а не «коврики cobalt»."""
    words = norm_text(exact_year(split_years(query)[0])[0]).split()
    if words and all(w in {"honda", "suzuki", "mitsubishi"} for w in words):
        return False  # просто «honda»: бывает и мотоцикл, и генератор
    return is_car(query) and all(w in CAR_WORDS or any(c.isdigit() for c in w) or len(w) < 3 for w in words)


def is_broken(title: str) -> bool:
    return any(kind == flags.BROKEN for kind, _ in flags.find(title))


def quartile(prices: list[float]) -> float:
    vals = sorted(prices)
    return vals[len(vals) // 4]


Items = list[tuple[Listing, float]]


def drop_outliers(items: Items, exact: Callable[[str], bool] | None = None) -> Items:
    """Убрать чужое по цене. Опора на дорогую четверть: дешёвых игр к приставке бывает большинство.

    `exact` подтверждает, что объявление ровно той же модели: тогда порог мягче,
    иначе настоящая находка уходит вместе с аксессуарами. Но вчетверо дешевле
    рынка это уже игра или геймпад: модель в их названии та же, а товар другой.
    """
    if not items:
        return []
    vals = sorted(p for _, p in items)
    top = vals[(len(vals) - 1) * 3 // 4]  # при малой выборке не берём единственную заоблачную цену
    kept = [x for x in items if x[1] >= top * OUTLIER or (exact is not None and x[1] >= top * MARKET_GAP and exact(x[0].title))]
    med = median([p for _, p in kept]) or 0
    return [x for x in kept if x[1] <= med * CEILING]


def align(markets: dict[str, Items], exact: Callable[[str], bool] | None = None) -> dict[str, Items]:
    """Рынок, где почти одни аксессуары, виден только рядом с остальными: сверяем с общей ценой.

    Точная модель не отсекается по дешевизне: она и бывает главной находкой."""
    meds = [median([p for _, p in items]) or 0 for items in markets.values() if len(items) >= MIN_SAMPLE]
    common = median(meds) if len(meds) > 2 else max(meds, default=0)
    floor = (common or 0) * MARKET_GAP
    roof = min(meds) * ABSURD if len(meds) > 1 else float("inf")
    return {key: [x for x in items if x[1] <= roof and (x[1] >= floor or (exact and exact(x[0].title)))]
            for key, items in markets.items()}


def copy_cut(prices: list[float]) -> float:
    """Верхняя граница копий или 0: в Средней Азии и на Балканах рядом с оригиналом продают подделки.

    Копии отличаются не словом в названии, а ценой в разы, и тянут обычную цену вниз.
    Признак смеси: разброс цен от трёх раз, причём с каждого края не меньше двух объявлений,
    одно залоченное или одно запечатанное не в счёт. Тогда то, что заметно дешевле дорогой половины,
    в расчёт обычной цены не идёт, а в выдаче остаётся с пометкой «похоже на копию».
    """
    if len(prices) < COPY_MIN * 2 or prices[0] <= 0 or prices[-COPY_MIN] < prices[COPY_MIN - 1] * COPY_SPREAD:
        return 0.0  # мало цен, ровный рынок или один выброс с краю: копий не видно, ничего не режем
    half = len(prices) // 2
    honest = (median(prices[half:]) or 0) * COPY_SHARE
    return max((p for p in prices[:half] if p <= honest), default=0.0)


def solid(items: Items, copies: bool = True) -> tuple[Items, float]:
    """Объявления, по которым считается цена: без сломанных, заблокированных и копий. И граница копий.
    copies=False: копий у товара не бывает (квартира, машина, приставка) либо модели тут разные."""
    whole = flip.sound(items)
    cut = copy_cut(sorted(p for _, p in whole)) if copies else 0.0
    return [x for x in whole if x[1] > cut], cut


def summary(items: Items, copies: bool = True) -> dict[str, Any]:
    """Цены площадки. `count` считает всё, что показано, цены только по исправным оригиналам."""
    if not items:
        return {"count": 0, "sound": 0}
    good, cut = solid(items, copies)
    prices = sorted(p for _, p in good or items)  # одни сломанные: лучше их цена, чем пустая строка
    out: dict[str, Any] = {"count": len(items), "sound": len(good), "min_rub": round(prices[0])}
    if cut:
        out["copy_rub"] = round(cut)  # дешевле этого — похоже на копию
    out.update({"low_rub": round(quartile(prices)), "median_rub": round(median(prices) or 0),
                "max_rub": round(prices[-1])})
    return out


Kind = tuple[str, bool]  # память (у машины годы) и «новое»
YEARS = 3  # машины сравниваем по три года выпуска: 2019-2021


def car_year(title: str) -> int:
    return max(title_years(title), default=0)


def kinds(items: Items, car: bool = False, copies: bool = True) -> dict[Kind, list[float]]:
    """Цены по памяти и состоянию: 128 ГБ не сравнивают с 512, а б/у с новым. Машины сравниваем по годам."""
    out: dict[Kind, list[float]] = {}
    for item, rub in solid(items, copies)[0]:
        year = (car_year(item.title) or made(item)) if car else 0
        if car and not year:
            continue  # без года непонятно, с чем сравнивать
        size = f"{year - year % YEARS}-{year - year % YEARS + YEARS - 1}" if car else flip.memory(item.title)
        out.setdefault((size, condition_kind(item.condition, item.title) == "new"), []).append(rub)
    return out


def alike(buy: dict[Kind, list[float]], sell: dict[Kind, list[float]]) -> tuple[Kind, float, float] | None:
    """Одинаковый товар на двух площадках: с известной памятью, и где объявлений больше. Обе цены обычные, середина рынка."""
    both = [k for k in buy if min(len(buy[k]), len(sell.get(k, ()))) >= MIN_SAMPLE]
    if not both:
        return None
    kind = max(both, key=lambda k: (bool(k[0]), min(len(buy[k]), len(sell[k]))))  # с названной памятью точнее
    return kind, median(buy[kind]) or 0, median(sell[kind]) or 0


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, relay: Relay, query: str, keys: list[str],
        stop: list[str] | None = None, weight: float | None = None, accessories: bool = False,
        note: Callable[[str], None] = lambda text: None, city: str = "",
        towns: dict[str, str] | None = None, deep: bool = False, budget: float | None = None) -> dict[str, Any]:
    """deep: ищут, что перепродать. Если в запросе нет модели, добираем цены на найденные модели.
    budget: покупка не дороже, в рублях. Обычная цена всё равно считается по всему рынку."""
    from . import hidden, life, sections  # они сами опираются на этот модуль

    fx.rates()  # один запрос курсов до параллельных потоков

    def town(key: str) -> str:
        """Город площадки: свой для её страны, если задан, иначе общий."""
        return (towns or {}).get(sources.REGISTRY[key].country, city)

    def cheap(key: str, native: int | None, city: str, channel: str) -> list[Listing]:
        """Отдельный запрос в пределах бюджета: среди свежих таких объявлений могло и не быть."""
        unit = fx.to_rub(1, sources.REGISTRY[key].currency)
        if not budget or not unit:
            return []
        search = sources.simple_search(key, query, CITY_LIMIT, price_max=budget / unit, city_id=native, city=cities.latin(city))
        try:
            return list(itertools.islice(sources.fetch(key, fetcher, search, relay=relay, channel=channel), CITY_LIMIT))
        except Exception:  # общий список уже есть, но человек должен знать, что дешёвое показано не всё
            rows[key]["partial"] = True
            return []

    cut: dict[str, str] = {}  # площадка оборвалась на середине: показываем собранное, но говорим об этом
    came: dict[str, list[Listing]] = {}  # что площадка уже отдала: не успела до дедлайна, покажем хотя бы это

    def pull(key: str) -> list[Listing]:
        try:
            found = ask(key, query)
        except Exception as exc:
            if not _NO_LINE.search(str(exc)):
                raise
            found = []
            cut[key] = str(exc)
        if not found and _NO_LINE.search(cut.get(key, "")):  # сеть моргнула: через пару секунд площадка обычно отвечает
            cut.pop(key)
            time.sleep(AGAIN)
            found = ask(key, query)
        # Somon по «хендай соната» находит одни колпаки, а сами машины подписаны «Hyundai Sonata»
        spelled = one_name(query)
        if spelled == query.lower() or key == "avito":  # Avito быстро закрывается от лишних запросов, а марки по-русски понимает сам
            spelled = ""
        floor = CAR_FLOOR if whole else 0
        if spelled and key not in cut and sum(relevant(x.title, query, stop or [], accessories, made(x))
                                              and (fx.to_rub(x.price, x.currency) or 0) >= floor for x in found) < FEW:
            try:
                found = found + ask(key, spelled)
            except Exception:  # первый ответ уже есть, второй был попыткой найти больше
                cut.pop(key, None)
        return found

    def ask(key: str, query: str) -> list[Listing]:
        city = town(key)
        native = cities.city_id(city, key)
        local = not native and cities.filters(city, key)
        paged = key in OLX_SITES or key in sources.LEAFED
        first = CITY_LIMIT if local or deep else LIMIT
        if key == "avito" and (local or deep):
            first = AVITO_LIMIT  # незнакомый город отбираем сами, а для перепродажи чем больше цен, тем точнее обычная
        search = sources.simple_search(key, query, DEEP_LIMIT if paged else first, city_id=native,
                                       city=cities.latin(city))
        search.pages, search.best = PAGES, True
        search.cars = whole
        channel = cfg.avito_channel
        if channel == "auto" and not cfg.proxies:
            channel = "relay"
        offers = sources.fetch(key, fetcher, search, relay=relay, channel=channel)

        def tail(got: list[Listing]) -> list[Listing]:
            """Дешёвые объявления отдельным заходом: если он не удался, оставляем то, что уже собрали."""
            try:
                return got + cheap(key, native, city, channel)
            except Exception as exc:
                if not got:
                    raise
                cut[key] = str(exc) or type(exc).__name__
                return got

        if not paged:
            got: list[Listing] = came.setdefault(key, [])
            try:
                for item in offers:
                    got.append(item)
            except Exception as exc:  # первая страница оборвалась: отдаём собранное до обрыва
                cut[key] = str(exc) or type(exc).__name__
            return tail(got)
        found: list[Listing] = came.setdefault(key, [])
        good, stop_at = 0, time.monotonic() + DEEP_SECONDS
        try:
            for item in offers:
                found.append(item)
                good += relevant(item.title, query, stop or [], accessories, made(item)) and cities.fits(city, item)
                if len(found) >= first and good >= ENOUGH:
                    break
                if len(found) >= first and time.monotonic() > stop_at:
                    cut[key] = "не успела показать всё"
                    break
        except Exception:
            if not found:
                raise  # следующая страница не открылась: показываем то, что уже есть
            cut[key] = "оборвалась на середине"
        return tail(found)

    markets: list[dict[str, Any]] = []
    rows: dict[str, dict[str, Any]] = {}
    pools: dict[str, Items] = {}
    raw: dict[str, Items] = {}  # до отсева чужих цен: среди дешёвых есть сломанное под ремонт
    seen: Counter[str] = Counter()
    # у запроса с моделью точный вариант не должен утонуть в чужом дешёвом
    same = ((lambda t: match.variant(t) == match.variant(query))
            if match.generation(query) else (lambda t: hardware.exact(t, query)) if hardware.asked(query) == "drive" else None)
    to_console = not accessories and consoles.asked(query)
    whole = not accessories and whole_car(query)
    for key in keys:
        src, place = sources.REGISTRY[key], town(key)
        rows[key] = {"source": key, "title": src.title, "country": src.country,
                     "currency": src.currency, "count": 0, "error": "", "closed": False, "partial": False, "items": [], "flips": [],
                     "repairs": [], "reasons": {}, "old_at": None, "others": 0, "no_rate": "", "unpriced": 0, "city": not place or cities.filters(place, key), "town": place}
        markets.append(rows[key])

    def take(key: str, found: list[Listing]) -> None:
        if not budget and key not in cut:
            life.sweep(db, key, f"{norm_text(query)}|{norm_text(town(key))}", found)
        good = []
        others = lost = 0
        once: set[Any] = set()
        for item in hidden.clean(db, found):
            # то же объявление дважды (поднятое платно или выложенное заново) не должно считаться за два
            # продавца берём и по номеру профиля: имя Avito пишет не всегда, а магазин заливает пачкой
            again = {item.uid, (norm_text(item.title), item.price, item.city, item.seller,
                                (item.raw or {}).get("user_id"))}
            if mark := dup.stamp(item):  # перезалив с теми же фото: тот же лот под новым id
                again.add(mark)
            if once & again:
                continue
            once |= again
            rub = fx.to_rub(item.price, item.currency)
            if not rub:
                if item.price and item.currency and relevant(item.title, query, stop or [], accessories, made(item)):
                    lost += 1  # цена есть, а курса нет: это не «ничего не нашлось»
                    rows[key]["no_rate"] = item.currency.upper()
                continue
            if not relevant(item.title, query, stop or [], accessories, made(item)) or trade_only(item.title, query):
                others += to_console and title_has(item.title, query) and consoles.grade(item.title) == consoles.OTHER
                continue
            if item.city:
                seen[item.city] += 1  # куда ещё посмотреть, если в городе пусто
            if whole and rub < CAR_FLOOR:
                continue  # бампер и магнитола к той же машине: их рынок вытеснил бы сами машины
            if cities.fits(town(key), item):
                good.append((item, rub))
        if to_console:
            fit = consoles.only(good, query, is_broken)
            rows[key]["others"] = others + len(good) - len(fit)  # страница скажет, что нашлось вместо приставок
            good = fit
        rows[key]["unpriced"] = lost
        raw[key] = good
        # в «наушниках akg» есть и модели за 900, и за 9000: дешёвая тут не приманка, а другая модель
        pools[key] = good if deep and not goods.key(query) else drop_outliers(good, same)

    def recall(key: str) -> None:
        """Площадка не ответила: берём то, что с неё собрали раньше, и говорим, за какое это число."""
        since = fresh_since(cfg.match.get("max_age_days"))
        if sources.REGISTRY[key].retail:  # в магазине за день и цена другая, и товара может не быть
            since = max(since, int(time.time()) - SHOP_FRESH)
        good = [(x, rub) for x, rub in sections.known(db, key, since)
                if relevant(x.title, query, stop or [], accessories, made(x)) and cities.fits(town(key), x)]
        if to_console:
            good = consoles.only(good, query, is_broken)
        if good:
            raw[key], pools[key] = good, drop_outliers(good, same)
            rows[key]["old_at"] = max(row["last_seen"] for x, _ in pools[key] if (row := db.get_listing(x.uid)))

    def settle(key: str, job: Any) -> None:
        title = sources.REGISTRY[key].title
        try:
            found = job.result()
        except Exception as exc:
            rows[key]["closed"] = sites.closed(key, str(exc))
            # товары с этой площадки уже собраны: страницу досмотрели не всю, но показывать есть что
            if rows[key]["count"]:
                rows[key]["partial"] = True
                note(f"{title}: ответила не до конца")
                return
            rows[key]["error"] = str(exc)[:200] or type(exc).__name__
            sites.note(db, key, 0, str(exc) or type(exc).__name__)
            recall(key)
            note(f"{title}: не ответила")
            return
        take(key, found)
        reason = cut.pop(key, "")
        if reason and found:
            rows[key]["partial"] = True
            note(f"{title}: ответила не до конца")
        elif reason:  # оборвалась, ничего не отдав: это молчание, а не «досмотрела не всё»
            rows[key]["error"] = reason[:200]
            sites.note(db, key, 0, reason[:200])
            recall(key)
            note(f"{title}: не ответила")
            return
        sites.note(db, key, len(found))
        note(f"{title}: ответила")

    # ждём площадки по мере ответа; зависшую не ждём дольше дедлайна, она не держит остальные
    deadline = float((cfg.http or {}).get("compare_deadline") or DEADLINE)
    pool = ThreadPoolExecutor(max_workers=6)
    jobs = {pool.submit(pull, key): key for key in keys}
    handled: set[str] = set()
    try:
        for job in as_completed(jobs, timeout=deadline):
            settle(jobs[job], job)
            handled.add(jobs[job])
    except TimeoutError:
        for job, key in jobs.items():
            if key in handled:
                continue
            if job.done():
                settle(key, job)
            elif some := list(came.get(key, ())):
                take(key, some)
                rows[key]["partial"] = True
                sites.note(db, key, len(some))
                note(f"{sources.REGISTRY[key].title}: ответила не до конца")
            else:
                rows[key]["error"] = f"не ответила за {round(deadline)} с"
                sites.note(db, key, 0, rows[key]["error"])
                recall(key)
                note(f"{sources.REGISTRY[key].title}: не ответила вовремя")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    if not (deep and not goods.key(query)):  # в общем запросе дешёвое это другая модель, а не аксессуар
        # аксессуар и игра того же варианта всё равно не наш товар: для отсева их не защищаем
        def far(t: str) -> bool:
            return bool(same and same(t) and not goods.key(t)
                        and not any(w in t.lower() for w in ACCESSORIES))
        pools = align(pools, far)
    priced: dict[str, dict[Kind, list[float]]] = {}
    car, years = is_car(query), set[int]()
    copies = bool(goods.key(query)) and not car and not consoles.asked(query)
    for row in markets:
        clean = sorted(pools.get(row["source"], []), key=lambda x: x[1])
        usual = [p for p, ok in zip(clean, editions.priced([x.title for x, _ in clean], query), strict=True) if ok]
        row.update({**summary(usual, copies), "count": len(clean)})
        priced[row["source"]] = kinds(usual, car, copies)
        if car:
            years |= {y for x, _ in clean if (y := car_year(x.title) or made(x))}
        found = raw.get(row["source"], [])
        own = [p for p in found if not budget or p[1] <= budget]
        shown = [p for p in clean if not budget or p[1] <= budget][:SHOW]
        if sources.REGISTRY[row["source"]].retail:  # в сетевой магазин свою вещь не продать: перепродажи там нет
            good, broken, why = [], [], {}
        elif match.generation(query):
            good, broken = flip.find([p for p in clean if not budget or p[1] <= budget], {}, clean), flip.repairs(own, clean)
            why = {x.uid: flip.verdict(x, rub, flip.sound(clean)) for x, rub in shown} if deep else {}
        else:  # «наушники akg»: K92 нельзя мерить ценой K361, каждая модель сравнивается только с такой же
            market = found
            if deep and not row["old_at"]:
                market, _ = sections.deepen(db, fx, fetcher, row["source"], own, found, note, relay, cfg.avito_channel, 50 if budget else sections.CHEAP)
            good, broken = sections.scan_finds(own, market)
            why = sections.reasons(shown, market) if deep else {}
        row["reasons"] = why  # страница подписывает на карточке, почему объявления нет в подборке
        for item, rub in {x.uid: (x, rub) for x, rub in [*clean, *found]}.values():
            if not row["old_at"]:  # собранное раньше уже в базе
                db.upsert_listing(item.to_row(), norm_text(item.title), rub)
        speed, bias = life.Pace(db, row["source"], query), life.bias(db)
        good = [(x, fair) for x, d in good if life.worth(fair := life.honest(d, speed.of(x.title), bias))]
        row["items"] = [listing_dict(db.get_listing(item.uid)) for item, _ in shown]
        row["repairs"] = [{"lot": listing_dict(db.get_listing(item.uid)), "deal": {**deal, "pace": speed.of(item.title)}}
                          for item, deal in broken]
        row["flips"] = [{"lot": listing_dict(db.get_listing(item.uid)), "deal": deal}
                        for item, deal in good]  # чистая разница, расходы вычтет страница

    ready = [m for m in markets if m.get("sound", 0) >= MIN_SAMPLE]
    # странице нужны все расходы: какие вычитать, пользователь решает галочками уже после поиска
    econ = {k: v for k, v in (cfg.econ or {}).items() if k not in ("count", "auto", "duty_pct")}
    links = []
    guess = auto.weigh(query)  # свой вес не вписали: прикидываем по виду товара
    for buy in ready:
        for sell in ready:
            if sources.REGISTRY[sell["source"]].retail:
                continue  # купить в магазине и продать на доске можно, наоборот нет
            if buy is sell or buy["source"][:6] == sell["source"][:6] == "vinted":
                continue  # Vinted показывает одни и те же вещи в разных странах
            pair = alike(priced[buy["source"]], priced[sell["source"]])
            if not pair:
                continue  # одинаковых по памяти и состоянию мало: прибыль была бы выдумкой
            (size, fresh), cost, price = pair
            deal = routes.best(round(cost), "RUB", round(price), "RUB", buy["source"],
                               sell["source"], fx, econ, cfg.routes, weight, guess)
            if deal:
                links.append({"buy": buy["source"], "sell": sell["source"], "memory": size, "new": fresh, "deal": {**deal.as_dict(), "auto_shipping": auto.shipping(buy["country"], sell["country"], fx, weight or guess),
                                       "auto_duty": auto.duty(buy["country"], sell["country"], deal.buy_rub, fx)},
                              "doubtful": deal.margin >= TOO_GOOD})
    links.sort(key=lambda x: (x["deal"]["profit_rub"] <= 0, x["doubtful"],
                              -x["deal"]["profit_rub"]))
    asked = colors.split(query)[1]
    plain = sum(not colors.named(x["title"]) for m in markets for x in m["items"]) if asked else 0
    return {"query": query, "no_color": plain, "mixed": not goods.key(query), "years": [min(years), max(years)] if len(years) > 1 and max(years) - min(years) >= YEARS and not _YEAR.search(query) else [], "city": city, "cities": [c for c, _ in seen.most_common(8)], "markets": markets, "links": links[:60], "weight_guess": None if weight else guess}
