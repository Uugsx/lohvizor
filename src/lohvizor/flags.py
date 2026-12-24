"""Что продавец написал в описании: поломка, блокировка, замена деталей, рассрочка.

Заголовок у разбитого и целого телефона одинаковый, разница только в описании.
`bad`: сравнивать с исправным нельзя. `warn`: можно, но сначала проверить.
"""
from __future__ import annotations

import html
import re
from functools import lru_cache

BROKEN, LOCKED, FAKE, PARTIAL, SEVERAL, DEFECT, REPAIRED, BATTERY, CREDIT, ORDER = (
    "broken", "locked", "fake", "partial", "several", "defect", "repaired", "battery", "credit", "order")
BAD = {BROKEN, LOCKED, FAKE, PARTIAL, SEVERAL}
LABELS = {BROKEN: "есть поломка", LOCKED: "заблокирован", FAKE: "копия, не оригинал", PARTIAL: "неполный комплект", SEVERAL: "в объявлении разные товары", DEFECT: "есть дефекты", REPAIRED: "меняли детали",
          BATTERY: "слабая батарея", CREDIT: "цена с условием: рассрочка или обмен", ORDER: "под заказ или предоплата"}

_PART = r"(?:экран|диспле|стекл|модул|матриц|батаре|аккумулятор|акб|корпус|крышк|камер|ekran|displey|batare)"

# каждое правило ловит саму проблему, отрицания проверяются отдельно. Слово ищем с начала:
# иначе «на экране работает» читается как «не работает»
_RULES = [(kind, re.compile(rx if kind in (FAKE, PARTIAL) else rf"(?<!\w)(?:{rx})", re.I)) for kind, rx in (
    (BROKEN, r"разбит\w*|розбит\w*|трещин\w*|тріщин\w*|треснут\w*|треснул\w*"
             r"|не\s+(?:работа\w+|включа\w+ся|включаются|заряжа\w+|ловит|видит\s+сим|прац\w+)|неисправ\w*|нерабоч\w*|барахл\w*"
             r"|(?:требу\w+|нуж\w+|под)\s+(?:\w+\s+)?(?:ремонт\w*|замен\w+)|на\s+запчаст\w*|утоп(?:лен|ленник)\w*|после\s+воды"
             r"|(?:полос\w*|пятн\w*|битые?\s+пиксел\w*)(?=[^.!\n]{0,25}(?:экран|диспле|матриц))"
             r"|(?:экран|диспле|матриц)\w*[^.!\n]{0,25}(?:полос\w*|пятн\w*|бит\w+\s+пиксел\w*|выгора\w+)"
             r"|без\s+(?:face|фейс|touch|тач)\s*-?(?:id|айди|ид)"
             r"|singan|ishlamay\w*|buzilgan|yorilgan|darz\s+ket\w*"
             r"|\bbroken|cracked|not\s+working|does\s?n.t\s+work|for\s+parts"
             r"|uszkodzon\w*|pękni\w*|pęknię\w*|nie\s+działa\w*|kaputt|defekt\w*|nu\s+func[tț]ioneaz\w*"),
    (LOCKED, r"\bзаблокирован(?!\w*(?:ые|ых|ыми?)\b)\w*|\bзалочен\w*|заблоч\w*|(?:забыл\w*|не\s+зна\w+)\s+(?:пароль|айклауд|icloud)"
             r"|(?:icloud|айклауд)\s+(?:lock\w*|заблок\w*|не\s+отвяз\w*)|bloklangan|(?:icloud|network|carrier|sim)[\s-]?locked|simlock\b|\bby-?pass\w*|\bбайпас\w*|обход\w*\s+(?:icloud|айклауд|активац\w*)"),
    (FAKE, r"(?:^|[.!\n]\s*)копия\s*(?:[.!,\n]|$)|\bcopy\b|\b1\s?:\s?1\b|реплик\w*|копия\s+(?:1\s*[:в]\s*1|люкс|оригинал\w*)|(?:это|полная|качественная)\s+копия|паль\b|replica\b|podróbk\w*"),
    (PARTIAL, r"(?:^|\bкейс\w*\s*(?:\+|и)\s*|\bтолько\s+)(?:один\s+)?(?:правый|левый|один)\s+наушник|\b(?:правый|левый)\s+или\s+(?:правый|левый)"
              r"|\bнет\s+(?:правого|левого|одного)\s+наушника|\bтолько\s+(?:кейс|коробка)\b"
              r"|\bпрода(?:м|ю|[её]тся)\s+(?:футляр[\s-]*аккумулятор|зарядный\s+(?:кейс|футляр))|потер\w+\s+(?:самих\s+)?наушник"),
    (DEFECT, r"дефект\w*|\bdefect(?!\s*free)\w*"),
    (REPAIRED, rf"(?:замен\w*|менял\w*|поменя\w*|помен\w+|переклеен\w*)\s+(?:\w+\s+){{0,3}}{_PART}\w*|{_PART}\w*\s+(?:\w+\s+){{0,2}}(?:замен\w*|менял\w*|поменя\w*|переклеен\w*|не\s*оригинал\w*|копия)"
               r"|восстановлен\w*|refurbished|refabricad\w*|generalüberholt|(?:ekran|displey|batare\w*|akb|akum\w*)\s+almash\w*|almashgan"
               r"|\bбыл\w*\s+в\s+ремонте|вскрывал\w*"),
    (CREDIT, r"цена\w*\s+(?:\w+\s+){0,3}(?:рассрочк\w*|кредит\w*|месяц\w*|(?:трейд|trade)[\s-]?[иi][нn]|обмен\w*)|(?:перв\w+|перш\w+)\s+взнос\w*"),
    (ORDER, r"под\s+заказ|предоплат\w*|привез[уе]м?\s+(?:под|из)|срок\s+доставки\s+\d"),
)]

# «без сколов, трещин»: отрицание действует на весь список, но не на «без коробки, экран разбит»
_NO_LIST = re.compile(r"\bбез\s+[\w-]+(?:\s*(?:,|и)\s*[\w-]+){0,5}\s*(?:,|и)\s*$", re.I)
_LISTED = re.compile(r"(?:трещин|дефектов|полос|пятен|ремонтов)\b", re.I)
_NO_INSIDE = re.compile(r"(?<!^)\b(?:без|нет|не\s+(?:меня|был|име|треб)\w*)\b|(?<!^)\bпод\s+замен", re.I)
# рассуждения магазина, а не описание этого товара: «бывает, приедете, а там телефон с дефектами»
_TALK = re.compile(r"\b(?:бывает|если|осторожно|специализир\w+|занимается|поможем|никакой|никокой|agar)\b", re.I)
_GUARD = re.compile(r"^[^.!\n,]{0,20}(?:защит\w+|пл[её]нк\w*)", re.I)
_NO_BEFORE = re.compile(r"(?:\bбез|\bнет|\bне(?!\s+много)|\bни(?:\s+разу)?|никаких|никогда|\bне\s+было|\bне\s+имеет|\bno|\bnot|without|never|\bbez|ohne|kein\w*|fără)"
                        r"(?:\s+(?!но\b|а\b|больш|значит|крит)[\w-]+){0,3}\s*$", re.I)
_NO_AFTER = re.compile(r"^\W{0,3}(?:\w+ +){0,2}?(?:нет\b|йў?қ|йук|не\s+(?:было|требу\w+|име\w+|менял\w*|производи\w+|наблюда\w+)|отсутству\w*|yo.{0,2}q\b|brak\b|\d+\s*%?\s*нет)", re.I)
_BATTERY = re.compile(r"(?:акб|аккум\w*|батаре\w*|[её]мкость\w*|состояни\w+\s+(?:акб|аккум\w*|батаре\w*)|batare\w*|battery\w*|bateri\w*|akb|yom\w*)"
                      r"[^\d%\n.]{0,25}(\d{2,3})\s*(?:%|проц|foiz)", re.I)
WEAK_BATTERY = 80
# поддельные наушники на досках Средней Азии и Балкан идут словами «премиум», «качество», «люкс»:
# на оригинале так пишут редко, поэтому смотрим только рядом с названием модели
_TWINS = re.compile(r"air\s?pods|airpods|айрподс|аирподс|эрподс|наушник\w*\s+air", re.I)
_TWIN_WORD = re.compile(r"\bпремиум\b|\bpremium\b|\bлюкс\b|\bкачеств\w*|\bqc\b|\bтоп\b|\bэлит\w*", re.I)

# «iPhone 13 icloud» в названии: так на досках Средней Азии продают привязанный к чужой учётке. «icloud чистый» это обычный
_ICLOUD = re.compile(r"(?=.*(?:iphone|айфон|ipad|айпад|macbook|макбук|watch)).*\b(?:icloud|айклауд)", re.I)
_CLEAN = re.compile(r"чист|свобод|отвяз|выйд|вышел|открыт|\bесть\b|\bок\b|\bok\b|toza|ochiq|bo.?sh\b|clean|free|unlocked|\b(?:без|нет)\b", re.I)
_PARTS = re.compile(_PART + r"|аккум", re.I)
_TAG = re.compile(r"<[^>]+>")


_PRICE = re.compile(r"(?<![\d.])(\d{1,3}[ \u00a0]\d{3}|\d{4,6})\s*(?:р\b|руб|₽)|\bцена\s+(\d{4,6})\b", re.I)
_BRAND = re.compile(r"\b[a-z]{3,}", re.I)


def _several(title: str, description: str) -> bool:
    """«Akg, Denon, Philips», а в описании у каждого своя цена: цена объявления ни к чему не относится."""
    names = sum(bool(_BRAND.search(part)) for part in re.split(r"[,/+;]", title))
    prices = {re.sub(r"\D", "", m[1] or m[2]) for m in _PRICE.finditer(description)}
    return (names >= 3 and len(prices) >= 2) or (names == 2 and len(prices) >= 3)


def _denied(text: str, start: int, end: int) -> bool:
    line = max(text.rfind(ch, 0, start) for ch in ".!?;\n,") + 1
    sentence = max(text.rfind(ch, 0, start) for ch in ".!?\n") + 1
    words = text[start:end]
    if (_NO_INSIDE.search(words) or _TALK.search(text[sentence:start]) or _GUARD.match(text[end:end + 40])
            or (_LISTED.match(words) and _NO_LIST.search(text[sentence:start]))):
        return True
    return bool(_NO_BEFORE.search(text[line:start]) or _NO_AFTER.match(text[end:end + 40]))


@lru_cache(maxsize=20000)
def find(text: str) -> tuple[tuple[str, str], ...]:
    """((вид, слова продавца), …) без повторов."""
    clean = _TAG.sub("\n", html.unescape(text or ""))
    out: dict[str, str] = {}
    for kind, rx in _RULES:
        for m in rx.finditer(clean):
            if kind in out:
                break
            if kind == FAKE and _PARTS.search(clean[max(0, m.start() - 40):m.end() + 25]):
                out.setdefault(REPAIRED, " ".join(clean[max(0, m.start() - 40):m.end() + 25].split()))
                continue  # копия детали, а не самого товара
            if kind == ORDER and "налич" in clean[max(0, m.start() - 40):m.end() + 25].lower():
                continue
            if not _denied(clean, m.start(), m.end()):
                a = max(clean.rfind(ch, 0, m.start()) for ch in ".!?\n") + 1
                stops = [i for ch in ".!?\n" if (i := clean.find(ch, m.end())) >= 0]
                a, b = max(a, m.start() - 60), min([*stops, m.end() + 60, len(clean)])
                out[kind] = " ".join(clean[a:b].split())
    title, _, rest = clean.partition("\n")
    if LOCKED not in out and _ICLOUD.search(title) and not _CLEAN.search(title):
        out[LOCKED] = title.strip()
    if _several(title, rest):
        out[SEVERAL] = title.strip()
    worn = [int(m[1]) for m in _BATTERY.finditer(clean) if 30 <= int(m[1]) < WEAK_BATTERY]
    if worn:
        out[BATTERY] = f"{min(worn)}%"
    if FAKE not in out and _TWINS.search(title) and (_TWIN_WORD.search(title) or _TWIN_WORD.search(rest[:200])):
        out[FAKE] = " ".join(title.split())[:80]
    return tuple(out.items())


def bad(title: str, description: str) -> bool:
    return any(kind in BAD for kind, _ in find(f"{title}\n{description}"))


def public(title: str, description: str) -> list[dict[str, str]]:
    """Для страницы: вид, подпись и цитата продавца."""
    return [{"kind": k, "level": "bad" if k in BAD else "warn", "label": LABELS[k], "quote": q}
            for k, q in find(f"{title}\n{description}")]
