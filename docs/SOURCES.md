# Площадки

| Ключ | Площадка | Валюта | Способ | Особенности |
| --- | --- | --- | --- | --- |
| `olx` | OLX.uz | UZS | JSON | город, состояние, тип продавца |
| `olx_kz` `olx_ua` `olx_pl` `olx_ro` `olx_bg` `olx_pt` | OLX других стран | местная | JSON | состояние, тип продавца |
| `avito` | Avito | RUB | JSON через relay | город: Москва и Петербург |
| `kleinanzeigen` | Kleinanzeigen.de | EUR | HTML | свежие первыми |
| `lalafo` | Lalafo.kg | KGS | JSON | тип продавца |
| `listam` | List.am | AMD | HTML | листается дальше первой страницы |
| `somon` | Somon.tj | TJS | HTML | без даты публикации |
| `bazos_sk` `bazos_cz` | Bazoš.sk, Bazoš.cz | EUR, CZK | HTML | поиск внутри раздела: общий закрыт в robots.txt |
| `dns` | ДНС | RUB | markdown через `r.jina.ai` | магазин: карточки, цена строкой |
| `mvideo` | М.Видео | RUB | markdown через `r.jina.ai` | магазин: цена только в окне карточки |

## Магазины России

ДНС и М.Видео закрыты для прямых запросов: ДНС отвечает 401 страницей Qrator, у М.Видео каталог
строится скриптом. Поэтому оба идут через читалку `r.jina.ai`, как Vinted. Выдачу магазина
разбирает сам источник по markdown: подпись картинки даёт название, ссылка `/product/<id>/` даёт
идентификатор, цена ищется только в окне между ссылкой и следующей карточкой — иначе «от 9 066₽/мес»
и «+125 бонусов» попадают в цену. Карточка без цены пропускается, повторный лот по второй ссылке
(рейтинг, отзывы) не дублируется. Оба магазина — `shop=True`, `country="RU"`.

Не завелись, проверено 23.12.2026: `market.yandex.ru` (капча даже через читалку), `citilink`
(читалка отдаёт только шапку, цены без товаров), `megamarket` (200 и текст «отключите VPN»),
`youla` (меню без выдачи), `pleer.ru` (пустая страница).

## Весь мир

Описаны одной строкой каждая в `sources/world.py`, свежие первыми, если площадка умеет.
Сайт, закрытый для программ, помечается `reader=True`: страницу забирает читалка `r.jina.ai`, а разбор остаётся
свой, по markdown. Так работают Vinted по странам и пара Njuškalo/Bolha — ключей и прокси для этого не нужно.

| Ключ | Площадка | Страна | Валюта |
| --- | --- | --- | --- |
| `preloved` | Preloved | GB | GBP |
| `craigslist_newyork` | Craigslist New York | US | USD |
| `craigslist_losangeles` | Craigslist Los Angeles | US | USD |
| `craigslist_chicago` | Craigslist Chicago | US | USD |
| `craigslist_miami` | Craigslist Miami | US | USD |
| `craigslist_houston` | Craigslist Houston | US | USD |
| `craigslist_sfbay` | Craigslist San Francisco | US | USD |
| `craigslist_seattle` | Craigslist Seattle | US | USD |
| `craigslist_atlanta` | Craigslist Atlanta | US | USD |
| `karrot_us` | Karrot | US | USD |
| `kijiji` | Kijiji | CA | CAD |
| `revolico` | Revolico | CU | USD |
| `leboncoin` | Leboncoin | FR | EUR |
| `marktplaats` | Marktplaats | NL | EUR |
| `tweedehands` | 2dehands | BE | EUR |
| `willhaben` | willhaben | AT | EUR |
| `blocket` | Blocket | SE | SEK |
| `finn` | FINN | NO | NOK |
| `dba` | DBA | DK | DKK |
| `tori` | Tori | FI | EUR |
| `jofogas` | Jófogás | HU | HUF |
| `njuskalo` | Njuškalo | HR | EUR |
| `bolha` | Bolha | SI | EUR |
| `vendora` | Vendora | GR | EUR |
| `vinted_uk` | Vinted UK | GB | GBP |
| `vinted_it` | Vinted IT | IT | EUR |
| `vinted_es` | Vinted ES | ES | EUR |
| `vinted_ie` | Vinted IE | IE | EUR |
| `vinted_lt` | Vinted LT | LT | EUR |
| `vinted_cz` | Vinted CZ | CZ | CZK |
| `vinted_sk` | Vinted SK | SK | EUR |
| `vinted_fr` | Vinted FR | FR | EUR |
| `vinted_us` | Vinted US | US | USD |
| `avito_ma` | Avito.ma | MA | MAD |
| `tayara` | Tayara | TN | TND |
| `haraj` | Haraj | SA | SAR |
| `mymarket` | MyMarket | GE | GEL |
| `chotot` | Chợ Tốt | VN | VND |
| `mudah` | Mudah | MY | MYR |
| `yahoo_fleamarket` | Yahoo! フリマ | JP | JPY |
| `jmty` | ジモティー | JP | JPY |

- Craigslist делится по городам, поэтому каждый город отдельной площадкой. Новый город: строка в `CITIES`.
- Vinted закрыт для прямых запросов (403 на всех странах), поэтому берётся через читалку `r.jina.ai`: она отдаёт
  разметку каталога, а мёртвые лоты с пометкой «больше не продаётся» пропускаются. Это единственная площадка
  в списке, которая ходит не напрямую.
- По городу ищут сами OLX.uz, Avito, Kleinanzeigen и Leboncoin. На остальных город отбирается из свежей
  выдачи, а где его нет (`city=False`), объявления показываются по всей стране.
- Vinted показывает одни и те же вещи в разных странах, поэтому связки Vinted → Vinted не считаются.
- Revolico: цены в песо пропускаются, официальный курс далёк от рыночного.

## Чего нет и почему

Проверено 22.12.2026. Обходы описаны в [BYPASS.md](BYPASS.md): капчу и вход они тоже не берут.

| Причина | Площадки |
| --- | --- |
| нужен вход | Facebook Marketplace |
| отказ программам (403, проверка браузера) | OfferUp, OLX Индия, Пакистан, Бразилия и Босния, Mercado Libre, Wallapop, Milanuncios, Subito, Carousell, Jiji, Gumtree Австралия и ЮАР, Ikman, Bikroy, Yad2, Skelbiu, Adverts.ie, DoneDeal, Tutti, Ruten, Shpock, Yapo, Kufar |
| запрещено в robots.txt | Gumtree UK, Bazoš, Expatriates.com |
| работает и без ключа | eBay (открытая выдача; с `EBAY_OAUTH_TOKEN` — API) |
| аукцион: цена не равна стоимости | Ricardo, Yahoo! Auctions |
| курс и цены не сопоставимы | Divar, Sheypoor |

Соблюдай правила площадок, не уменьшай интервалы без нужды.

# Контракт источника

Для простой площадки хватит строки в `SITES` из `world.py`. Источник посложнее — модуль в `src/lohvizor/sources/`, который превращает параметры поиска в
поток `Listing`. Всё, что ниже по течению, работает только с `Listing`, поэтому
новый источник не требует правок в сопоставлении и экономике.

## Обязательный вид модуля

```python
from collections.abc import Iterator

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing

SOURCE = "kleinanzeigen"      # ключ источника, он же префикс uid
CURRENCY = "EUR"              # валюта площадки; пересчёт делает fx


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    ...
    yield Listing(source=SOURCE, ext_id=str(iid), title=title, url=url,
                  price=price, currency=CURRENCY, city=city, raw=payload)
```

Требования к модулю:

1. `fetch` — генератор, отдаёт `Listing` по мере разбора, не собирает всё в список без нужды.
2. `ext_id` уникален внутри площадки и стабилен: он основа uid (`source:ext_id`), повторный upsert обновляет запись, а не дублирует.
3. `url` абсолютный и открывается в браузере без авторизации.
4. `price` — число или `None`; валюта строго в `CURRENCY`, ничего не пересчитывается вручную.
5. Параметры берутся из `search.source_query(SOURCE)` плюс `search.query`; посторонних ключей в запрос не подмешивается.
6. Сетевые сбои пробрасываются исключением наверх: их учитывает `engine.run_search` в `errors` и `runs`.
7. Заголовок отдаётся как есть, без накрутки «модель + память» — нормализацией занимается `normalize.py`.

## Регистрация

Одна строка в `REGISTRY` (`sources/__init__.py`):

```python
Source("mysite", "MySite.de", "DE", "EUR", mysite.fetch)
```

Ключ без цифры `2` (она разделяет направление `olx2mysite`) и без двоеточия. После этого
площадка сама появляется в сравнении, боте, маршрутах и `probe`. Параметры в поиске по
конфигу: `searches[].sources.mysite`, модуль берёт их через `search.source_query("mysite")`.
Другая страна OLX добавляется строкой в `olx.SITES`, код не нужен.

## Обязательные тесты

1. `tests/fixtures/<source>_page.json` — урезанный реальный ответ (2–3 объявления, идентификаторы можно оставить).
2. Юнит на парсер: из фикстуры получается ровно N `Listing` с нужными полями; пустой ответ не даёт исключения, а даёт пустой поток.
3. Юнит на параметры: `SourceQuery.as_params()` уходит в запрос ровно теми ключами, что заданы.
4. Живой прогон вручную: `lohvizor config.yaml probe <source> --query "..." --limit 3` и запись результата в PR.

## Транспорт и блокировки

Площадка может резать по IP или требовать подписи запроса. Транспортные
особенности держим в модуле источника, а не в `http_client`:

- заголовки и `Referer`, если без них приходит отказ;
- отдельный транспорт, если нужен другой канал (как `relay.py` для Avito): класс
  с `available()`, `note_ok()`, `note_fail()` и счётчиком `stats`, чтобы работал
  карантин;
- если нужен токен или ключ приложения — константа в модуле с комментарием, где
  её брать, и `SourceQuery.extra` для переопределения.

## Чего не делать

Не парсить DOM, если есть JSON. Не тянуть Selenium без нужды. Не глотать
исключения молча — пустой поток без причины выглядит как «объявлений нет».
Не зашивать город и категорию в URL: они приходят из конфига.
