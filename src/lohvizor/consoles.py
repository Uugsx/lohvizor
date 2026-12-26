"""Приставка или игра к ней: на «PlayStation 5» площадки отдают и диски, и геймпады, и подставки.

Там, где приставок почти нет (Vinted в Литве), игр в выдаче большинство, и «обычной ценой
приставки» становилась цена игры. Название делим на три случая: точно приставка, точно
не она и «непонятно». Непонятное решает цена: «Elden Ring PS5» стоит как игра, а «PS5 срочно» как приставка.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .normalize import respell

SURE, DOUBT, OTHER = "sure", "doubt", "other"
TOKEN = 2000  # руб.: дешевле приставок не бывает, так пишут «цена договорная» (1 динар, 1 евро)
ALONE = 9000  # руб.: точных приставок рядом нет, тогда непонятное от этой цены считаем приставкой, игры столько не стоят
FLOOR = 0.5  # непонятное название дешевле половины приставки: это игра или аксессуар

_PLATFORM = re.compile(
    r"(?<!\w)(?:(?:sony\s+)?(?:play\s?station|плейстейшн|плейстешн|пс|ps)\s*-?\s*(?P<ps>[1-5])(?!\w)"
    r"|(?:sony\s+)?(?:play\s?station|плейстейшн|плейстешн)(?!\w)"
    r"|(?:microsoft\s+)?(?:xbox|иксбокс)(?:\s+(?P<xb>series|one|360))?(?:\s*[xsхс](?!\w))?(?!\w)"
    r"|(?:nintendo|нинтендо)\W+(?:switch|свитч)(?:\s*(?P<sw>2)(?!\w)(?!\s*(?:pad|joy|джо|дж|игр|gr[ay]|gam|con(?!s)|man|jeu|jue|spel|spiel|пульт|гейм)))?(?!\w)"
    r"|steam\s+deck(?!\w))", re.I)

_CONSOLE = r"konsol|konzol|console|consola|konsool|консол|приставк|pristavk|prystavk|máy\s+(?:chơi\s+)?game|κονσόλ|კონსოლ"
# слова, которые бывают только у самой приставки
_BODY = re.compile(rf"\w*(?:{_CONSOLE})\w*|(?<!\w)(?:slim|слим|fat|фат|cfi|cuh|chassis|سليم)(?!\w)"
                   r"|(?<!\w)(?:500|512|800|825|1000)\s*(?:gb|гб|go)?(?!\w)|(?<!\w)[12]\s*(?:tb|тб|to)(?!\w)"
                   r"|本体|有機el|дисковод|diskovod|(?<!\w)nap[eę]d|ревизи", re.I)
# игры и аксессуары на языках площадок; «игровая консоль» и «žaidimų konsolė» сюда не попадают
_THING = re.compile(
    r"(?<!\w)(?:"
    rf"(?:gr[ay]|gier|games?|игр[аыу]?|гра|ігр[аи]|žaidim\w*|zaidim\w*|spēl\w*|spel(?:en|let)?|spiele?|mäng\w*|peli(?!konsol)\w*|jeux?"
    rf"|juegos?|giochi|gioco|jogos?|hra|hry|játék\w*|joc(?:uri)?|o['ʻ‘’]?yin\w*|ойын\w*)(?!\w)(?!\s+(?:{_CONSOLE}))"
    r"|controllers?|controll?er\w*|kontroll?er\w*|контроллер\w*|gamepad\w*|геймпад\w*|джой\w*|joy-?(?:stick|con)\w*|dżojstik\w*"
    r"|controls?|controles?|comandos?|ventila[dt]or\w*|вентилятор\w*|fridge|micro\s?sd|sandisk|memory\s+card|wheel|amiibo|arcade\s+stick|thrustmaster|диски|disky|płyt[ay]|dual\s?(?:sense|shock)\w*|дуал\s?(?:сенс|шок)\w*|pad(?:y|a|ów|s)?|pultel\w*|pult\w*|пульт\w*|ohjai\w*|manette\w*|mando\w*|ovlada\w*"
    r"|stand|stovas|stoj\w*|подставк\w*|holder|laikikl\w*|uchwyt\w*|teline\w*|hållare|halter\w*|support[oi]?"
    r"|ładowar\w*|ladowar\w*|įkrovi\w*|ikrovi\w*|charg\w*|зарядн\w*|lade\w*|stacja|dock\w*"
    r"|headset\w*|headphones?|słuchaw\w*|sluchaw\w*|ausin\w*|наушник\w*|kuulok\w*|casque|cuffie|hörlurar|pulse"
    r"|brelo\w*|figur\w*|фигурк\w*|plakat\w*|poster\w*|steelbook|opakowanie|(?<!в )(?<!с )(?<!без )коробк\w*|case|etui|skin\w*|sticker\w*|naklej\w*|наклейк\w*"
    r"|faceplates?|panel\w*|панел\w*|cover\w*|obudow\w*|чехол\w*|чехл\w*|cooler|cooling|охлажд\w*|vertical"
    r"|cable|kabel\w*|laidas|кабел\w*|ssd|dysk\w*|kamer\w*|camera|камер\w*|vr\s?2?|portal\w*|remote|volante|kierownic\w*|руль"
    r"|monitor\w*|телевизор\w*|televizor\w*|tv|laptop\w*|ноутбук\w*|đĩa|tay\s+cầm|παιχνίδι\w*|χειριστήρι\w*|თამაშ\w*|ჯოისტიკ\w*"
    r"|العاب|ألعاب|لعبة|يد|سماعة|аккаунт\w*|account\w*|konto|подписк\w*|subscription|plus|ключ\w*|key|code|kod)(?!\w)|ソフト|スタンド|ケース|冷蔵庫|ストレージ|カバー|(?:コントローラー|リモコン)(?!等|なし|無し|欠品)", re.I)
_PLUS = re.compile(r"[+&]")
# впереди приставки: «Диск Spider-Man PS5», «FIFA 24 PS5», «Кнопки PS5». После неё это может быть и подарок, и версия с дисководом
_LEAD = re.compile(r"(?<!\w)(?:диск[аи]?(?!\s+верс)|кнопк[аи]|fifa|фифа|spider\W?man|человек.паук|gta|god\s+of\s+war|assassin\S*\s+creed|call\s+of\s+duty|mortal\s+kombat|cyberpunk"
                   r"|uncharted|gran\s+turismo|red\s+dead|hogwarts|last\s+of\s+us|nba\s+2k\d*|ufc|fc\s?2\d)(?!\w)", re.I)
# «PS5 + геймпад», «PS5 с 2 играми», «dwa pady»: вещь в придачу к приставке, а не вместо неё
_WITH = re.compile(r"[+,&]|(?<!\w)(?:с|со|и|з|та|z|ze|i|with|and|su|ir|ar|un|mit|und|avec|et|con|y|e|och|ja|bilan|va"
                   r"|\d+|два|две|dwa|dwie|two|dvi|du|zwei|deux|dos|w(?=/)|sans|without|bez|без|ohne|sin|sem|senza|uden|uten|utan|no|com|cu|med|met|og|os|samt|plus|με|και|مع|و|комплект\w*|komplekt\w*|zestaw|bundle|подар\w*)(?!\w)", re.I)
# «Nba 2K27 na PS5», «Ładowarka do PS5»: названа приставка, к которой вещь подходит
_FOR = re.compile(r"(?<!\w)(?:для|под|на|na|do|for|für|pour|para|per|pentru|för|til|voor|pre|pro)\s*$", re.I)
_CALM = re.compile(
    r"(?:\d+|sony|microsoft|playstation|play|station|edition|edycja|wersja|версия|disc|disk|digital|диджитал|cyfrow\w*|blu|ray|series|one|pro|про|lite"
    r"|[xsхс]|gb|гб|tb|тб|и|с|в|на|z|w|i|the|brand|sealed|tested|works?|working|great|excellent|mint|perfect|sale|new|like|used|very|good|condition|white|black|biał\w*|czarn\w*|bel\w*|бел\w*|чёрн\w*|черн\w*|balt\w*|juod\w*"
    r"|нов\w*|б|у|бу|nowa|nowy|nauj\w*|naudot\w*|używan\w*|uzywan\w*|neu|uusi|jaun\w*|yangi|идеал\w*|отлич\w*|хорош\w*|состояни\w*|stan|idealn\w*|bardzo|dobry"
    r"|гаранти\w*|gwaranc\w*|garanti\w*|warranty|рассрочк\w*|торг\w*|срочно|продам|продаю|sprzedam|parduod\w*|sotiladi|обмен\w*|оригинал\w*|original\w*"
    r"|комплект\w*|komplekt\w*|полный|pilna|pełny|zestaw|в|упаковк\w*|(?:モデル|ホワイト|ブラック|グレー|ネオン|ブルー|レッド|新品|未開封|未使用|美品|中古|デジタル|エディション|日本語専用|スリム|セット|版|品|の|保証付)+|jp|eu|usa|oled|box|япон\w*|ростест|рст)", re.I)


# «Avec une manette - PlayStation 5»: придача названа раньше самой приставки
_WITH_LAST = re.compile(r"(?<!\w)(?:с|with|avec|con|com|cu|mit|med|met|w/)\s+(?:\w+\s+)?$", re.I)


def _platforms(text: str) -> set[str]:
    return {f"{m.lastgroup}:{m.group(m.lastgroup).lower()}" for m in _PLATFORM.finditer(text) if m.lastgroup}


def _left(text: str) -> list[str]:
    """Слова, про которые не ясно, при чём они: обычно это название игры."""
    return [w for w in re.findall(r"\w+", _BODY.sub(" ", _PLATFORM.sub(" ", text))) if not _CALM.fullmatch(w)]


def asked(query: str) -> bool:
    """Ищут саму приставку, а не «Elden Ring PS5» и не «геймпад PS5»."""
    query = respell(query)
    return bool(_PLATFORM.search(query)) and not _THING.search(query) and not _left(query)


_REVISION = re.compile(r"(switch|свитч)\s+(?=[12]\s*(?:-?[а-я]{1,2}\s+)?(?:ревизи|rev))", re.I)


def other_switch(title: str, query: str) -> bool:
    """Switch и Switch 2 это разные приставки, вторая вдвое дороже."""
    asked_for, sold = ([bool(m["sw"]) for m in _PLATFORM.finditer(text) if re.search("switch|свитч", m[0], re.I)] for text in (query, _REVISION.sub(r"\1 v", title)))
    return bool(asked_for and sold) and asked_for[0] not in sold


def grade(title: str) -> str:
    """Что продают в объявлении, где названа приставка."""
    title = respell(title)
    name = _PLATFORM.search(title)
    if not name:
        return DOUBT
    body, thing = _BODY.search(title), _THING.search(title)
    if thing and not (body and body.start() < thing.start()):
        first, second = sorted((name.span(), thing.span()))
        joint = _WITH if name.start() < thing.start() else _PLUS  # «Ładowarka na 2 pady ps5» это зарядка
        extra = (joint.search(title[first[1]:second[0]]) or _WITH_LAST.search(title[:thing.start()])) and not _FOR.search(title[:name.start()])
        return DOUBT if extra else OTHER
    lead = _LEAD.search(title[:name.start()])
    if lead and not (body and body.start() < lead.start()) and not (_PLUS.search(title[lead.end():name.start()]) or "," in title[lead.end():name.start()]):
        return OTHER
    if _FOR.search(title[:name.start()]) and not (body and body.start() < name.start()):
        return OTHER
    if body:
        return SURE
    if not _left(title):
        return SURE if len(_platforms(title)) < 2 else DOUBT
    return OTHER if len(_platforms(title)) > 1 else DOUBT  # «PS4/PS5: Dark Souls»: игра сразу для двух поколений


def only(items: list[tuple[Any, float]], query: str, spare: Callable[[str], bool] | None = None) -> list[tuple[Any, float]]:
    """Оставить приставки: непонятное название проходит, только если и цена как у приставки.

    `spare` отмечает названия, которые не трогаем: сломанная приставка и должна стоить дёшево."""
    if not asked(query):
        return items
    grades = [grade(x.title) for x, _ in items]
    sure = sorted(p for (_, p), g in zip(items, grades, strict=True) if g == SURE and p >= TOKEN)
    typical = sure[(len(sure) - 1) * 3 // 4] if sure else 0  # дорогая четверть: среди «точных» попадаются и пустые коробки
    return [pair for pair, g in zip(items, grades, strict=True)
            if (g == SURE and pair[1] >= TOKEN) or (spare is not None and spare(pair[0].title))
            or (g == DOUBT and pair[1] >= (typical * FLOOR or ALONE))]
