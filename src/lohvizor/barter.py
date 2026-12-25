"""Что продавец написал про обмен: согласен ли, на что, кто доплачивает и сколько.

Слова об обмене стоят и там, где меняться не хотят: «без обмена», «меняли экран», «обмен и возврат 14 дней»,
«trade-in: выкупим ваш старый телефон». Поэтому сначала отбрасываем чужое, потом смотрим отказ, и только потом условия.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from functools import lru_cache

from . import editions, goods, match
from .normalize import norm_text, one_script

YES, NO, SHOP, SILENT = "yes", "no", "shop", ""
YOU, THEM, BOTH, EVEN = "you", "them", "both", "even"  # кто доплачивает: ты, продавец, как договоритесь, никто
EXACT, FITS, ANY, CLOSE, OTHER = "exact", "fits", "any", "close", "other"
LEVELS = (EXACT, FITS, ANY, CLOSE, OTHER)  # от «хочет именно это» до «хочет другое»
MAX_WANTS = 140

_TAG = re.compile(r"<[^>]+>")
_ROOT = re.compile(
    r"(?<!\w)(?:обмен(?!н)\w*|обмін(?!н)\w*|поменяю\w*|поменяюсь|поміняю\w*|махнусь|бартер\w*|меняю(?:сь)?\b|міняю\b"
    r"|obmen\w*|almash(?:aman|amiz|tiraman|tiramiz|ish|ishga|inamiz)\b|ayirbosh\w*|айирбош\w*|алмаш(?:аман|амиз|тираман|тирамиз|иш|ишга)\b"
    r"|алишаман|alishaman|айырбас\w*|schimb(?:uri|urile|ul)?\b|zamian\w*|zamieni\w*|замян\w*|troco\b|troca\b|trocas\b|permut\w+"
    r"|tausch\w*|[ée]chang\w*|cambio\s+por|scambi\w*|takas\w*|trade[sd]?\b(?![\s-]*in\b)|trading\b|swap\w*|keičiu|mainau|maiņa|vahetan|vyměním|vymením|zamjena\w*|mijenjam)", re.I)
_OWN_VERB = re.compile(r"(?:меняю|обменя|поменя|міняю|обміня|поміня|махн|almash|алмаш|zamieni|troco|keičiu|mainau|vahetan|vym|mijenjam)", re.I)
# обмен тут не сделка: возврат по гарантии, передача данных, обменный фонд
_ASIDE = re.compile(r"обмен\w*\s*(?:и|или|/)\s*возврат|обмен\w*\s+(?:данн|опыт|валют|сообщ|информац|брак|ключ)\w*|обмен\w*\s+по\s+гарант", re.I)
_ASIDE_BEFORE = re.compile(r"(?:(?:возврат|проверк)\w*\s*(?:и|или|/|,)|дн\w{1,3}\s+(?:на|для)|\bпо|гарант\w+\s+(?:на|и)|пункт\w*|ребл\w*)\s*$", re.I)
_PART = re.compile(r"^\s*(?:в\s+связи|из-за|так\s+как|потому|т\.\s?к)|^\W*(?:\w+\W+){0,3}?(?:экран|диспле|стекл|модул|батаре|аккум|акб|корпус|крышк|камер|термо|паст|кулер|резин|масл|bater|akku|display|screen|ecran|ekran)", re.I)
_NO_BEFORE = re.compile(r"(?:\bбез|\bне|\bнет|\bни|\bникак\w+|\bкроме|\bfara|\bfără|\bnu\b(?:\s+\w+){0,3}|\bnie\b|\bbez\b|\bno\b|\bnot\b|\bnon\b|\bsem\b|\bnão\b|\bsin\b|\bpas\s+d|\bsans|\bkein\w*|\bне\s+предлагать)"
                        r"(?:[\s,/]+(?:торг\w*|и|а|or|и/или|на|рассматрива\w+|интерес\w+|предлага\w+|нужен|нужн\w+|хочу|буду|de|for)){0,4}[\s/,]*$", re.I)
_ONLY_SALE = re.compile(r"только\s+(?:продажа|продаю|за\s+деньги|деньги|нал\w*)|faqat\s+(?:sotuv|pulga|naqd)", re.I)
_NO_AFTER = re.compile(r"^(?:\s*(?:,|/|\bи\b|\bили\b|\bh[aá]m\b|\bva\b)\s*\w+){1,3}\s+(?:нет|[yj]o.{0,2}q)\b|^\W{0,3}(?:(?:и|или|/)?\s*(?:торг\w*|вариант\w*|variant\w*|техник\w*|бартер\w*|обмен\w*|т\.?\s?д|т\.?\s?п|меня|мне|пожалуйста|вообще|совсем|тоже|никак\w+)\W{1,3}){0,3}"
                       r"(?:нет\b|не(?!\s+(?:только|важно|обязател|против|исключ))\b|ни\s+на|неинтерес|недоступ|исключ|yo\b|y[oóòu].{0,2}[qk]\b|йў?қ\b|й?ю[кх]\w*|йук\w*|йух\w*|йок\b|kerakm\w+|керакм\w+|жок\b|жоқ\b|nie\b|exclus|qilinmaydi|қилинмайди|бўлмайди|bo.?lmaydi)", re.I)
_LEFT_OUT = re.compile(r"(?:друг\w+|ин\w{2}|остальн\w+|прочи\w+)\s+(?:вариант\w*|предложени\w*)?\s*(?:для\s+|на\s+)?$", re.I)
_TRADE_IN = re.compile(r"(?:trade|трейд|трэйд)\W{0,5}(?:in\b|ин\b)|в\s+зач[её]т|выкуп\w*|скупк\w*|скупа\w+|обмен\w*\s+(?:(?:вашего|вашу|ваше|вашей|любой)\s+)?стар\w+"
                       r"|сда(?:ть|йте|вайте)\s+(?:свой|свою|сво[её]|стар\w+)|buyback", re.I)
_STORE = re.compile(r"(?<!без )(?:рассрочк|кредит)(?!\w*\s+нет)|магазин|работаем|ежедневно|режим\s+работ|наш\w*\s+(?:сайт|адрес|сервис)|скупк|выкуп|покупаем|приходите|у\s+нас\s+(?:можно|вы)", re.I)
# «обменяйте старое на новое», «вы можете обменять», «обмен вашего товара на наш»: так говорит магазин
_CLERK = re.compile(r"^(?:обменя(?:йт\w*|ем)|обменива(?:ем|йте))|(?:вы\s+)?можете\s+(?:\w+\s+)?обменять|можно\s+(?:\w+\s+)?обменять|обмен\w*\s+(?:ваш\w+|стар\w+|люб\w+\s+стар\w+)\s+\w+", re.I)
_YOURS = re.compile(r"^(?:люб\w+\s+)?(?:ваш\w*|сво\w+)\s+(?:устройств|техник|вариант|товар|девайс|гаджет|вещ)\w*\W*$", re.I)
_ANY = re.compile(r"люб\w+\s+(?:вариант|техник|ваш|друг|предлож|вещ|товар|устройств)|предлагайте|предложите|ваши\s+(?:вариант|предложен)|интересн\w+\s+(?:вариант|предложен)|рассмотрю\s+(?:все|разн|вариант|предложен|и\s+друг)"
                  r"|(?:что|чем)[\s-]*(?:нибудь|либо|то)|разн\w+\s+вариант|есть\s+вариант|и\s+т\.?\s?д|anything|any\s+offer|propuner|oferte|variantlar|вариантлар", re.I)
_STRICT = re.compile(r"(?:обмен|меняю)\w*\s+только|только\s+(?:обмен\w*\s+)?на\b|друг\w+\s+(?:вариант\w*|предложен\w*)[^.!\n]{0,25}\bне\b", re.I)
# после чего начинается то, что хотят взамен
_TO = re.compile(r"^(?P<own>[^:,;]{0,70}?)(?:(?<!\w)(?:только\s+)?(?:на|for|cu|pe|na|(?:за|za)(?!\s*\d)|gegen|contre|por|con|pret|į)\s+(?!ваш\w*\s+услов|выгодн|сам\w+\s+выгодн|встреч|мест|улиц|фото|гран\w+|экран\w*|корпус\w*|процессор\w*|гарант\w*)|\s*:\s*)(?P<to>.+)$", re.I | re.S)
_AFTER_UZ = re.compile(r"^[\s:–-]*(?:(?:bor|бор|faqat|факат|фақат)\s*[:\-–]?\s*)+(?P<to>[^.!\n]{2,70}?)\s*(?:lari|model\w*?)?(?:ga|га)\b", re.I)
# «Obmen bor 12/13 mini», «обмен 13 pro»: в объявлении об iPhone хватает номера
_BARE = re.compile(r"^\s*(?:(?:bor|бор|есть|на)\s*:?\s*)?(?P<to>\d{1,2}(?![\d.]|\s*(?:%|\$|gb|гб|tb|тб|oy|ой\b|мес|дн|ming|тыс|шт|x|х))(?:\s*(?:pro|max|mini|plus|про|макс|мини|плюс)|\s*(?:/|,|\byoki\b|\bva\b|\bили\b|\bи\b)|\s?(?:dan|дан|-)|\s*(?:ga|га)?\s*$)[^.!\n]{0,60})", re.I)
_TO_UZ = re.compile(r"([\w+][\w +./-]{1,40}?)\s*(?:ga|га|qa|ка)\s*$", re.I)
_CUT = re.compile(r"\s*[,(]?\s*(?:\b(?:с|со|или|можно|возможн\w*|плюс|\+)\s+)*\b(?:(?:ваш|мо|тво|небольш|любо)\w*\s+(?:или\s+(?:с\s+)?(?:мо|ваш)\w*\s*)?)?(?:доп(?:лат\w*|лачу|лачива\w*)?\b|торг\w*|прода[мюж]\w*|звон\w*|пиш\w*|писать|обращ\w*|предлагайте|состояни\w*|"
                  r"в\s+(?:хорош|отличн|идеальн|полн)\w*|телефон\s+в\b|прош[уе]\b|пожалуйста|самовывоз|доставк\w*|цена\b|narx\w*|нарх\w*|tel\b|тел\b|diferen\w*|доп\b).*$", re.I | re.S)
_STOP = re.compile(r"[.!?;\n](?!\d)")
_SPLIT = re.compile(r"\s*(?:,|/|;|\||\n|\.(?!\d)|\bили\b|\bлибо\b|\bva\b|\s+(?=(?:iphone|айфон|samsung|самсунг|xiaomi|redmi|honor|huawei|pixel|oppo|vivo|poco)\s+\w)|\bи\s+(?=[a-zа-я]*\s*\w*\d)|\bили\s+же\b|\byoki\b|\bёки\b|\bsau\b|\bor\b|\blub\b|\bабо\b)\s*", re.I)

_BOTH = re.compile(r"\b(?:мо\w{1,2}|сво\w{1,2})\s*(?:[,/]|или)\s*(?:\w+\s+){0,3}ваш\w*\s+доп|\bваш\w*\s*(?:[,/]|или)\s*(?:\w+\s+){0,3}мо\w{1,2}(?:\s+доп|\b)|в\s+(?:обе|любую|ту\s+или\s+(?:иную|другую)|люб\w+)\s+сторон|с\s+любой\s+сторон|с\s+обеих\s+сторон|обоюдн|ikki\s+tomon|икки\s+томон|diferen[tț]\w*\s+(?:in|în)\s+ambele", re.I)
_EVEN = re.compile(r"без\s+(?:каких[\s-]*либо\s+)?доплат|ключ\s+(?:в|на)\s+ключ|равноценн|баш\s+на\s+баш|один\s+(?:к|в)\s+од(?:ному|ин)\b|\bровный\s+обмен|обмен\s+ровн|teppa[\s-]?teng|теппа[\s-]?тенг|straight\s+(?:swap|trade)", re.I)
_YOU_PAY = re.compile(r"(?:ваш\w*|твое[йю]|вы)\s+(?:\w+\s+){0,2}?доп(?:л\w*|\b)|доплат\w*\s+(?:с\s+)?(?:ваш\w*|вас|вашей|тебя)|\bс\s+вас\s+доп|(?:ustiga|устига)[^.!\n]{0,25}(?:olaman|berasiz|bersangiz|оламан|берасиз)|plus\s+cash\s+from\s+you", re.I)
_THEY_PAY = re.compile(r"(?:\bмо(?:ей|я|ю|ими?|ой)|\bс\s+меня|\bя)\s+(?:\w+\s+){0,2}?доп(?:л\w*|\b)|\bдоплачу\b|доплат\w*\s+(?:с\s+)?(?:мо\w+|меня)|(?:ustiga|устига)[^.!\n]{0,25}(?:beraman|бераман)|i\s+(?:can\s+|will\s+)?add\s+cash|ofer\s+diferen", re.I)
_HIDDEN_FEE = re.compile(r"(?:скрыт\w+|дополнительн\w+|никаких|реальн\w+[^.!\n]{0,20})\s+(?:условий\s+и\s+)?доплат\w*|доплат\w*\s+за\s+(?:доставк|гарант)|без\s+доплат\s+за", re.I)
_PAID = re.compile(r"доп(?:л\w*|\b)|ustiga|устига|diferen", re.I)
_SUM = re.compile(r"(?<![\w.])(\d{1,3}(?:[ \u00a0.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(млн|миллион\w*|mln|тыс\w*|тр\b|т\.\s?р|ming|минг|к\b|k\b)?\s*(\$|у\.?\s?е|usd|долл\w*|€|eur|евро|₽|руб\w*|р\b|сум\w*|so.?m\w*|₸|тенге|тг\b|lei|zł)?", re.I)
_TIMES = (("мл", 1e6), ("ми", 1e6), ("ml", 1e6), ("т", 1e3), ("к", 1e3), ("k", 1e3))
_CUR = (("$", "USD"), ("у", "USD"), ("usd", "USD"), ("долл", "USD"), ("€", "EUR"), ("eur", "EUR"), ("евро", "EUR"), ("₽", "RUB"), ("р", "RUB"),
        ("сум", "UZS"), ("so", "UZS"), ("₸", "KZT"), ("т", "KZT"), ("lei", "RON"), ("zł", "PLN"))


@dataclass(frozen=True)
class Offer:
    """Условия обмена из одного объявления."""

    stance: str = SILENT   # yes, no, shop или пусто: про обмен не написал
    wants: str = ""        # на что меняет, словами продавца
    anything: bool = False  # готов рассматривать разное
    strict: bool = False   # «только на …»
    pay: str = ""          # кто доплачивает
    amount: float = 0.0    # сколько, если назвал
    currency: str = ""     # валюта доплаты, если назвал
    quote: str = ""        # фраза, по которой это поняли


def _sentence(text: str, at: int) -> tuple[int, int]:
    """Границы фразы вокруг места `at`."""
    start = max((m.end() for m in _STOP.finditer(text, 0, at)), default=0)
    stop = _STOP.search(text, at)
    return start, stop.start() if stop else len(text)


def _wants(text: str, m: re.Match[str]) -> str:
    """На что меняют: слова после «на», а у узбекских фраз перед глаголом с «ga»."""
    start, end = _sentence(text, m.end())
    tail, verb = text[m.end():end], bool(_OWN_VERB.match(m[0]))
    if bare := _BARE.match(tail):
        return _CUT.sub("", bare["to"]).strip(" ,:")
    before = _TO_UZ.search(text[start:m.start()].rstrip())
    if before and re.match(r"(?:obmen|almash|ayirb|айирб|алмаш|алиш|alish|обмен)", m[0], re.I):
        return before[1].strip()
    if after := _AFTER_UZ.match(tail):  # «Obmen bor: Samsung S, iPhone ga»
        return after["to"].strip(" ,:")
    found = _TO.match(tail)
    if found:
        out, colon = found["to"], tail[:found.start("to")].rstrip().endswith(":")
    elif not verb and re.match(r"\s*\(?\s*\w", tail) and (match.generation(_CUT.sub("", tail)) or named(BRANDS, _CUT.sub("", tail))):
        out, colon = tail, False  # «обмен samsung z flip», «Обмен iPhone 14»
    else:
        return ""
    # «Обмены на: айфон 13. Хуавей пура 70. Пиксель 8»: список продолжается следующими короткими фразами
    for _ in range(5):
        nxt = _STOP.search(text, end + 1)
        piece = text[end + 1:nxt.start() if nxt else len(text)].strip() if end < len(text) else ""
        if not piece or len(piece) > 28 or not match.generation(piece) or not (colon or match.generation(out)):
            break
        out, end = f"{out}, {piece}", nxt.start() if nxt else len(text)
    return _CUT.sub("", out).strip(" ,.:-–(\"«")[:MAX_WANTS]


def _surcharge(text: str) -> tuple[str, float, str]:
    """Кто доплачивает, сколько и в чём. «Без скрытых доплат» это про магазин, а не про обмен."""
    text = _HIDDEN_FEE.sub(" ", text)
    side = (BOTH if _BOTH.search(text) else YOU if _YOU_PAY.search(text) else THEM if _THEY_PAY.search(text)
            else EVEN if _EVEN.search(text) else "")
    word = _PAID.search(text)
    if not side and not word:
        return "", 0.0, ""
    if side in (EVEN, BOTH) or not word:
        return side or BOTH, 0.0, ""
    for m in _SUM.finditer(text, word.end(), min(len(text), word.end() + 30)):
        value = float(re.sub(r"[ \u00a0.,](?=\d{3}(?!\d))", "", m[1]).replace(",", "."))
        unit, cur = (m[2] or "").lower(), (m[3] or "").lower()
        value *= next((k for start, k in _TIMES if unit.startswith(start)), 1)
        currency = next((c for start, c in _CUR if cur.startswith(start)), "")
        if value >= 1000 or currency:  # «доплата 2 варианта» это не сумма
            return side or BOTH, value, currency
    return side or BOTH, 0.0, ""


@lru_cache(maxsize=20000)
def read(title: str, description: str, business: bool = False, marked: bool = False) -> Offer:
    """Разобрать объявление. marked: площадка сама пометила цену словом «Обмен»."""
    text = one_script(_TAG.sub("\n", html.unescape(f"{title}\n{description or ''}")))
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    trade_in = _TRADE_IN.search(text)
    refused, clerk, quote, wants, spans = False, False, "", "", []
    anything = strict = False
    for m in _ROOT.finditer(text):
        start, end = _sentence(text, m.end())
        before, after = text[start:m.start()], text[m.end():end]
        if _ASIDE.match(text[m.start():end]) or _ASIDE_BEFORE.search(before) or (_OWN_VERB.match(m[0]) and _PART.match(after)):
            continue
        if _LEFT_OUT.search(before):  # «другие варианты обмена не рассматриваю»: уточнение, а не отказ
            strict = True
            continue
        if _NO_BEFORE.search(before) or _NO_AFTER.match(after):
            refused = True
            continue
        if _CLERK.search(text[max(start, m.start() - 25):min(end, m.end() + 40)]) and not re.search(r"(?:готов|хочу|хотел\w*|могу)\s+$", before, re.I):
            clerk = True
            continue
        spans.append((start, end))
        asked = _wants(text, m)
        if re.fullmatch(r"\W*(?:[yj]o.{0,2}q|йўқ|йук|нет)\W*", asked, re.I):  # «Obmen bormi: yoq»
            spans.pop()
            refused = True
            continue
        quote, wants = quote or text[start:end].strip(), wants or asked
    if not spans and trade_in and not business and not _STORE.search(text) and (to := _TO.match(text[trade_in.end():_sentence(text, trade_in.end())[1]])):
        spans, wants = [_sentence(text, trade_in.start())], _CUT.sub("", to["to"]).strip(" ,.:")[:MAX_WANTS]  # частник: «trade-in на технику Apple»
        quote = text[slice(*spans[0])].strip()
    if not spans:
        if marked and not refused:
            return Offer(YES, anything=True)
        if refused or (_ONLY_SALE.search(text) and not marked):
            return Offer(NO)
        return Offer(SHOP) if trade_in or clerk else Offer()
    old = re.search(r"\bстар\w+", wants, re.I) and trade_in
    if business or clerk or old or _STORE.search(text) or re.fullmatch(r"нов\w*", wants, re.I):  # зачёт в магазине, а не обмен вещами
        return Offer(SHOP, quote=quote[:MAX_WANTS])
    # условия ищем во фразе об обмене и в следующей: «Обмен. Доплата с вас»
    near = " . ".join(text[a:_sentence(text, min(len(text), b + 2))[1]] for a, b in spans)
    pay, amount, currency = _surcharge(near)
    if _YOURS.match(wants) or (match.generation(title) and not re.search(r"\d\s*(?:gb|tb|гб|тб)", wants, re.I) and all(
            match.generation(x) == match.generation(title) and match.variant(x) == match.variant(title) for x in _SPLIT.split(wants) if x)):
        wants = ""  # «на ваше устройство» и повтор своего названия ничего не уточняют
    anything = not wants or bool(_ANY.search(near))
    strict = strict or bool(_STRICT.search(near))
    return Offer(YES, wants, anything and not (strict and wants), strict, pay, amount, currency, " ".join(quote.split())[:MAX_WANTS])


# --- подходит ли моя вещь -------------------------------------------------
KINDS = {name: re.compile(rx, re.I) for name, rx in {
    "phone": r"телефон|смартфон|\bтел\b|iphone|айфон|galaxy\s*(?:s|a|z|note)|самсунг|samsung(?!\s*(?:tab|buds|watch|qled|tv))|redmi|xiaomi|сяоми|ксиоми|\bpoco\b|honor|хонор|huawei|хуавей|pixel|пиксель|realme|infinix|tecno|айфн|флагман|андроид|android|\bvivo\b|oppo|oneplus|telefon|smartphone",
    "tablet": r"ipad|айпад|планшет|galaxy\s*tab|planshet|tablet",
    "watch": r"\bчас(?:ы|ов)\b|apple\s*watch|galaxy\s*watch|garmin|soat\b",
    "ears": r"наушник|airpods|аирподс|эйрподс|galaxy\s*buds|quloqchin|headphone",
    "laptop": r"ноутбук|ноут\b|macbook|макбук|noutbuk|laptop|ультрабук|thinkpad",
    "console": r"приставк|консол|playstation|\bps\s?[345]\b|\bпс\s?[345]\b|xbox|иксбокс|nintendo|нинтендо|switch|steam\s*deck|стим\s*дек|pristavka",
    "gpu": r"видеокарт|\brtx\b|\bgtx\b|\brx\s?\d{3,4}|videokarta",
    "pc": r"\bпк\b|компьютер|системн\w+\s+блок|\bкомп\b|kompyuter|\bpc\b|imac",
    "tv": r"телевизор|\btv\b|televizor", "camera": r"фотоаппарат|камер[ауы]\b|canon|nikon|sony\s*a\d|fujifilm|gopro",
    "bike": r"велосипед|велик\b|velosiped|bicycle|bike\b", "scooter": r"самокат|samokat|scooter", "moto": r"мотоцикл|скутер|мопед|питбайк|moto(?:cicl|r)",
    "car": r"\bавто\b|автомобил|машин[ауы]\b(?!\s+для)|\bмашину\b|cobalt|кобальт|nexia|нексия|gentra|джентра|камри|camry|\bлада\b|\bваз\b|приор[ауы]|spark|malibu|\bavto\b|mashina",
    "home": r"квартир|\bдом\b|участок|участк|kvartira|uchastka|\buy\b|hovli"}.items()}
BRANDS = {name: re.compile(rx, re.I) for name, rx in {
    "apple": r"apple|iphone|айфон|айфн|macbook|макбук|ipad|айпад|airpods|imac|\bэпл\b|яблок", "samsung": r"samsung|самсунг|galaxy|\bfold\b|\bflip\b", "xiaomi": r"xiaomi|сяоми|ксиоми|redmi|\bpoco\b",
    "huawei": r"huawei|хуавей|honor|хонор", "google": r"pixel|пиксель", "sony": r"playstation|\bps\s?\d|\bпс\s?\d|sony", "xbox": r"xbox|иксбокс", "nintendo": r"nintendo|нинтендо|switch", "dyson": r"dyson|дайсон", "bbk": r"\bvivo\b|oppo|oneplus|realme|\biqoo\b", "other": r"nokia|motorola|infinix|tecno|\bzte\b|nothing\s*phone|asus|lenovo|\bhp\b|acer|\bmsi\b"}.items()}
_VAGUE = re.compile(r"устройств|аппарат|гаджет|девайс|что[\s-]*то|техник|вещь|вещи|вариант", re.I)
GAME = re.compile(r"\bигр(?:а|ы|у|ами|ой)?\b|\bдиск\w*|\bgames?\b", re.I)
_NEWER = re.compile(r"\b(?:и|или)?\s*(?:выше|новее|старше|лучше)\b|yuqori|юкори|(?:dan|дан)\s+(?:baland|katta|kuchli|tepa|yuqor)|or\s+(?:newer|better|higher|above)|\+\s*$", re.I)
_CODE = re.compile(r"[a-z]+\d|\d+[a-z]|^(?:rtx|gtx|rx|gt|i\d|r\d)\b")


def named(rules: dict[str, re.Pattern[str]], text: str) -> set[str]:
    return {name for name, rx in rules.items() if rx.search(text)}


def _number(generation: str) -> tuple[str, int]:
    family, _, model = generation.partition(":")
    digits = re.search(r"\d+", model)
    return family, int(digits[0]) if digits else 0


def _piece(piece: str, mine: str, newer: bool) -> str:
    """Одно желание против моей вещи."""
    mine_gen, asked_gen = match.generation(mine), match.generation(piece)
    kinds, brands = named(KINDS, piece), named(BRANDS, piece)
    if asked_gen:
        (family, want), (own, have) = _number(asked_gen), _number(mine_gen)
        if family != own:
            return OTHER
        better = match.variant(piece) <= match.variant(mine) and editions.marks(piece) == editions.marks(mine)  # просят 13, а у меня 13 Pro: тем более
        if want == have:
            return EXACT if better else CLOSE
        return (FITS if have > want else OTHER) if newer else CLOSE  # «15 и новее», а у меня 13
    wanted = goods.key(piece)
    if any(_CODE.search(part) for part in wanted):
        if goods.same(mine, goods.squash(mine), wanted):
            return EXACT
        return CLOSE if kinds & named(KINDS, mine) else OTHER
    if _VAGUE.search(piece) and not brands:
        return ANY
    if brands:
        same = brands & named(BRANDS, mine) and (not kinds or kinds & named(KINDS, mine))
        return FITS if same else OTHER
    if kinds:
        return FITS if kinds & named(KINDS, mine) else OTHER
    words = [w for w in norm_text(piece).split() if len(w) > 2]
    return EXACT if words and set(words) <= set(norm_text(mine).split()) else OTHER


@lru_cache(maxsize=20000)
def fit(offer: Offer, mine: str, own: str = "") -> str:
    """Насколько моя вещь подходит под желание продавца. own: что меняет он сам («iPhone 12 на 13 Pro»)."""
    if offer.stance != YES:
        return ""
    if GAME.search(offer.wants) and not GAME.search(mine):
        return OTHER  # «обмен игр PS5»: приставка им не нужна
    if not offer.wants:
        return ANY
    family = _number(match.generation(own))[0]
    newer, best = bool(_NEWER.search(offer.wants)), ANY if offer.anything else OTHER
    for piece in filter(None, _SPLIT.split(offer.wants)):
        full = f"{family} {piece}" if family and re.match(r"\d{1,2}\b(?!\s*(?:гб|gb|тб|tb|тыс|млн))", piece) and not named(KINDS, piece) else piece
        best = min(best, _piece(full, mine, newer), key=LEVELS.index)
    return best
