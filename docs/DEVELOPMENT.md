# Разработка

Для тех, кто запускает lohvizor из исходников или правит код. Обычным пользователям хватит
[README](../README.ru.md) и [инструкции](INSTALL.md).

## Окружение

```bash
make dev        # .venv и dev-зависимости, пакет ставится editable
make config     # config.yaml из примера
make check      # ruff, pyflakes, mypy и pytest: то же гоняет CI
make ui-test    # страница в jsdom на подставных площадках, нужен Node.js 18+
```

`make ui-test` поднимает программу с выдуманными объявлениями (`tests/ui/serve.py`) и проходит
страницу как пользователь: поиск, фильтры, «Показать ещё», «только с фото», недавние запросы,
кнопку «Следить», все вкладки (и спрятанные в «Настройках»), английский перевод. Любая ошибка JavaScript или
непереведённая строка валит проверку. CI делает то же на Ubuntu.

Нужен Python 3.11 или новее. Порядок работы, ветки и стиль описаны в [CONTRIBUTING.md](../CONTRIBUTING.md).

## Команды

```bash
.venv/bin/lohvizor config.yaml probe avito --query "iPhone 13" --limit 3   # проверить канал Avito
.venv/bin/lohvizor config.yaml once                                        # разовый прогон поисков из конфига
.venv/bin/lohvizor config.yaml watch --interval 300                        # то же по кругу
.venv/bin/lohvizor config.yaml ui --port 8765                              # веб-приложение
.venv/bin/lohvizor config.yaml bot                                         # Telegram-бот, docs/BOT.md
.venv/bin/lohvizor config.example.yaml demo                                # конвейер на фикстурах, без сети
```

Остальные команды: `init`, `report`, `fx`, `start`, `launch`, `stop`, `setup`, `shortcut`,
`autostart`. Справка: `lohvizor --help`.

`once` пишет в лог `fetched/stored/pairs/errors` по каждому поиску, `--search имя` ограничивает
прогон одним поиском. `report` печатает верхние пары из базы.

## Конфиг

Все ключи с комментариями лежат в `config.example.yaml`. Пример поиска:

```yaml
searches:
  - name: iphone-13
    direction: both            # olx2avito | avito2olx | both
    query: iPhone 13
    must_keywords: [iphone, 13]
    exclude_keywords: [копия, ремонт, донор]
    olx:   { city_id: 4, category_id: 85, price_min: 1500000, price_max: 12000000 }
    avito: { location_id: 637640, category_id: 84 }
    limit: 40
```

Экономика (`econ`), пороги сопоставления (`match`), таймауты и прокси (`http`) и канал Avito
(`avito`) настраиваются там же. Токен Telegram берётся из окружения (`TG_TOKEN`, `TG_CHAT`), их
записывает в `.env` команда `lohvizor setup`, образец в `.env.example`.

## Устройство

Конвейер: источники → нормализация → сопоставление → экономика → уведомления и выдача. Добавление
площадки не требует правок в сопоставлении.

| Документ | О чём |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | слои, поток данных, границы правок |
| [SOURCES.md](SOURCES.md) | список площадок, контракт источника, обязательные тесты |
| [MATCHING.md](MATCHING.md) | веса, пороги, целевые запросы |
| [ECON.md](ECON.md) | формула сделки, пошлины, отбор |
| [ROUTES.md](ROUTES.md) | свои маршруты доставки |
| [OPERATIONS.md](OPERATIONS.md) | каналы, прокси, служба, диагностика |
| [API.md](API.md) | HTTP-ручки веб-приложения |
| [adr/](adr) | принятые решения |

Веб-приложение без пароля и слушает только `127.0.0.1`.

## Выпуск версии

1. Подними версию в `pyproject.toml` и `src/lohvizor/__init__.py`, допиши `CHANGELOG.md`.
2. Слей изменения в `main`.
3. Поставь тег `vX.Y.Z` и отправь его: `git tag v1.2.0 && git push origin v1.2.0`.

Workflow `release` сам соберёт приложения для Windows, macOS и Linux, проверит их и выложит в
Releases с текстом из `packaging/notes.md`.

## Выпуск версии

1. Поднять номер в `pyproject.toml` и `src/lohvizor/__init__.py`, в `CHANGELOG.md` заменить «Не выпущено» на номер.
   Написать `packaging/news/1.2.3.md`: что нового для людей, сначала по-английски, потом по-русски. Без него тест не пройдёт.
2. Отправить ветку `fix/…`, `feat/…` или `release/…`: `ci` проверит её на Linux и Windows ещё до слияния.
3. Влить в `main`, дождаться `ci` и поставить метку `v1.2.3`: `release` соберёт файлы и выложит их все сразу.

Свободных Маков у GitHub бывает мало. Поэтому тесты на Mac живут в отдельном `mac` и выпуск не держат, файл для
Apple Silicon при отказе собирается на другом виде Маков, а не начатые задания `retry` запускает снова сам, до восьми
попыток. Если задание началось и упало, это настоящая ошибка, её надо чинить.
