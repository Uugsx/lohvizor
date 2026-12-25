# HTTP API

Сервер поднимается командой `lohvizor config.yaml ui --port 8765` и слушает только
loopback. Формат — JSON, коды ошибок штатные для FastAPI (`404`, `422`).
Аутентификации нет. Чтобы чужой сайт в том же браузере не мог нажимать кнопки
программы, `POST` принимается только с `Content-Type: application/json` или с
заголовком `X-Lohvizor`, остальное получает `403`.

## Состояние

`GET /api/state` — снимок рантайма: путь к БД, курсы, счётчики записей, состояние
канала Avito (`ok`, `note`, `channel`, счётчики relay), прокси, настройки
экономики, флаг Telegram.

`POST /api/fx` — сбросить кэш курсов и перечитать CBU.

`GET /api/categories` — дерево категорий, пустой список до первого обновления.

`POST /api/categories/refresh` — обход каталога категорий, отдаёт `job`. Если OLX отдал пустой список или
меньше половины прежнего, прежний остаётся, а задание заканчивается ошибкой.

## Площадки и сравнение

`GET /api/sources`: площадки, страна, валюта, число объявлений в базе, включена ли.

`POST /api/compare`: живой опрос, отдаёт `job`. Тело: `query`, `sources` (ключи), `stop`,
`weight`, `accessories`. В результате `markets` (число, минимум, четверть, медиана, пять
дешёвых) и `links` (покупка по четверти, продажа по медиане, с маршрутом).

## Сканы

`POST /api/scan`

```json
{"category_id": 85, "city_id": 4, "pages": 2, "query": ""}
```

Запускает задание: сторона OLX листается по категории и городу, сторона Avito —
целевыми запросами по моделям, найденным в свежих заголовках OLX. Ответ
`{"job": "<id>"}`.

`GET /api/job/{id}` — шаги задания, `done`, `error`, результат. Опрос до `done`.

`POST /api/job/{id}/stop`: остановить поиск, обмен, скан раздела или сбор спроса. Начатая страница дочитается,
новых запросов не будет, состояние станет `stopped`. Остальные задания отвечают `409`.

`GET /api/sections`: разделы площадки OLX, параметр `source` (например `olx`). Отдаёт `at` (когда собраны) и `tree`.

`POST /api/sections/refresh`: собрать разделы заново, параметр `source`. Отдаёт `job`.

## Выдача

`GET /api/flips`: что перепродать внутри одной площадки по уже собранному. Параметры: `source`, `q`, `city`.

`GET /api/analysis` — пары по направлению. Параметры: `direction`
(`откуда2куда`, например `olx2avito`, `olx_kz2avito`), `category`, `q`, `min_margin`, `min_profit`, `limit`.
Пороги по умолчанию 0.3 и 4000; `min_margin=0&min_profit=0` показывает всё,
включая сделки ниже порога. Живые пары идут первыми; если пары нет, цена продажи
синтетическая (`synthetic: true`) и в `live`, `best_margin`, `total_profit` не входит.

`GET /api/cheap` — дешёвые объявления OLX относительно локальной медианы.

`GET /api/listings` — список объявлений: `source`, `q`, `category`, `sort`
(`price_asc` | `price_desc` | `fresh`), `limit` (до 200).

`GET /api/listing/{uid}` — карточка (`cond`: `new` | `used` | пусто) и до восьми сравнимых объявлений
с похожестью, история цены `history`. uid вида `olx:1234567890`.

`GET /api/shops`: товары в магазинах и скидки по словам. `POST /api/shops` с `{"url": "…", "target": 5000}`,
`DELETE /api/shops/{id}`, `POST /api/shops/check`, `POST /api/shops/words` с `{"words": "…", "max_rub": 5000}`,
`DELETE /api/shops/words/{id}`

`GET /api/hidden`, `POST /api/hidden` с `{"uid": "…", "whole_seller": false}` и `POST /api/hidden/restore` с `{"key": "…"}`:
что больше не показывать

`POST /api/listing/{uid}/seen` — отметить объявление просмотренным (обновляет
`last_seen`).

`POST /api/listing/{uid}/status`: статус сделки, тело `{"status": "work"}`
(`work` | `bought` | `sold` | `dropped`). `GET /api/deals`: все сделки с первым фото и `first_price`,
ценой при первом показе, если она с тех пор менялась.

`GET /api/export.csv` — выгрузка пар, `;`-разделитель, UTF-8 с BOM, колонки
включают обе ссылки и признак `цена_продажи` (`живая` | `демо`). Параметры те же, что у `/api/analysis`.

## Слежение и управление

`GET|POST /api/watch`, `DELETE /api/watch/{id}`: подписки бота для основного чата. Без бота `409`.
`POST /api/section` принимает `category_id`, `q` или оба; `GET/POST /api/stock` это склад; `GET /api/sites` и
`POST /api/sites/check` это состояние площадок.

`gain` в `POST` включает охоту: приходят только объявления с прибылью не меньше этой суммы в `price_cur`.
`GET` отдаёт и `stop`, чтобы страница узнала уже существующее слежение.
Тело `POST`: `query`, `sources`, `stop`, `city` и необязательные `price_min`, `price_max`, `price_cur`
(код валюты, `RUB` по умолчанию), `condition` (`new` | `used` | пусто), `private_only`. Повтор той же
подписки обновляет её условия и отдаёт `existed: true`.
Перепутанные `price_min` и `price_max` меняются местами, `0` значит «без границы». Если цена задана,
а валюта незнакомая, ответ `422`.
`POST /api/bot/connect` (`token`), `GET /api/bot/connect`: подключение бота, `state`:
`wait` | `done` | `timeout` | `error`. `POST /api/shutdown`: выключить, нужен заголовок `X-Lohvizor`.

## Настройки

`GET /api/settings` — `econ`, `match`, `http`, `proxies`, флаг Telegram.

`GET /api/cities?sources=olx,kleinanzeigen`: подсказки для поля «Город». `POST /api/compare` и
`POST /api/watch` принимают `city`.

`GET /api/update`: вышла ли новая версия, ссылка на файл. `POST /api/update` `{"on": false}` отключает проверку, `{"skip": "1.5.0"}` прячет одну версию, `{"check": true}` спрашивает GitHub сразу.

`GET /api/autostart`, `POST /api/autostart` `{"on": true}`: запуск вместе с системой.

`POST /api/settings`: правка `home` (страна), `lang` (`ru`, `en`), `routes`, `sources` (заменяются целиком), `econ`, `match` и `proxies`: переданные ключи
сливаются с текущими, остальные сохраняются; пишется в
`config.yaml` через `save_yaml`, сервер подхватывает без рестарта.

## Проверка канала

`POST /api/probe/avito` — три объявления с текущего канала и его состояние.
`ok: false` вместе с `error` значит, что канал не отвечает.

## Служебное

`GET /api/regions` — список регионов для формы скана.

Статика `/` и `/web/*` отдаётся из `src/lohvizor/web`.

## Ошибки

`404` — нет задания, объявления, ресурса. `422` — тело запроса не по схеме
(`ScanIn`, `SettingsIn`) или неизвестный `direction`. `500` — исключение в обработчике, текст уходит в ответ,
полный лог — в stdout сервера.

## Пример

```bash
curl -s -X POST http://127.0.0.1:8765/api/probe/avito | jq '.ok, .items[0].title'
curl -s 'http://127.0.0.1:8765/api/analysis?min_margin=0&min_profit=0&limit=20' | jq '.items[0]'
```

`POST /api/photos` `{"uids": []}`: у каких объявлений такое же фото есть у чужих. `POST /api/backup`: сохранить базу и
настройки в «Загрузки», ответ `{"path"}`. `POST /api/restore`: тело запроса файл копии, нужен заголовок `X-Lohvizor`.

`POST /api/update/install`: скачать и поставить новую версию, ответ `{"job"}`. `GET /api/stock/{uid}/advert`: черновик
объявления о продаже. `GET /api/demand?source=olx`: спрос, модели со скоростью продажи, ценой и лучшей находкой.
`POST /api/demand` `{"source": "olx"}` собирает ходовые товары (ответ `{"job": …}`), `POST /api/demand/auto`
`{"source": "olx", "on": true}` включает сбор раз в день. `GET /api/digest`, `POST /api/digest` `{"on": true}`: утренняя сводка бота.

`POST /api/report/preview` `{"text", "contact", "error", "hide", "lang", "details"}`: что уйдёт автору, ответ
`{"draft", "body", "ready", "issue"}`, ничего не отправляет. `POST /api/report/send` `{"draft", "shot"}`: отправить показанное.
