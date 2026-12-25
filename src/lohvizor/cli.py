from __future__ import annotations

import argparse
import atexit
import errno
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from . import __version__
from . import config as config_mod
from .config import Search
from .db import Db
from .engine import run_search
from .fx import Fx
from .http_client import Fetcher
from .i18n import echo, tr
from .notifier import Notifier
from .relay import Relay
from .sources import REGISTRY, avito, olx
from .sources import fetch as fetch_source

BOT_ALIVE_SEC = 120
STOP_TIMEOUT = 15  # сек
LAUNCH_TIMEOUT = 60  # сек: первый запуск на медленном диске долгий


def _boot(cfg_path: str, look: bool = False):
    """look: команда только читает. Папка закрыта для записи: смотрим в копию базы."""
    cfg = config_mod.load(cfg_path, make=not look)
    folder = cfg.db.parent
    if look and not (folder.exists() and os.access(folder, os.W_OK) and (not cfg.db.exists() or os.access(cfg.db, os.W_OK))):
        spare = Path(tempfile.mkdtemp(prefix="lohvizor-")) / cfg.db.name
        atexit.register(shutil.rmtree, spare.parent, ignore_errors=True)
        for tail in ("", "-wal"):
            if (part := cfg.db.with_name(cfg.db.name + tail)).exists():
                shutil.copyfile(part, spare.with_name(spare.name + tail))
        cfg.db = spare
    db = Db(cfg.db)
    try:
        db.housekeep()  # раз в сутки, иначе ничего не делает
    except Exception as exc:  # чистка не должна мешать запуску
        echo(f"чистка базы пропущена: {type(exc).__name__}: {exc}")
    fetcher = Fetcher(cfg)
    fx = Fx(db, fetcher, cfg.fx)
    tg = cfg.tg()
    tg_cfg = cfg.notify.get("telegram") or {}
    notifier = Notifier(tg[0] if tg else None, tg[1] if tg else None, db,
                        bool(tg_cfg.get("disable_preview")))
    return cfg, db, fetcher, fx, notifier


MIN_INTERVAL = 60  # сек: чаще площадки начинают отказывать


def port_number(text: str) -> int:
    if not text.isdigit() or not 1 <= int(text) <= 65535:
        raise argparse.ArgumentTypeError(tr("порт это число от 1 до 65535"))
    return int(text)


FX_NOTES = {"live": "курсы ЦБ Узбекистана, только что",
            "cache": "курсы ЦБ Узбекистана из кэша",
            "stale": "ЦБ Узбекистана не ответил, курсы из старого кэша",
            "fallback": "ЦБ Узбекистана не ответил, курсы запасные и могут сильно отличаться"}


def fx_note(fx: Fx) -> str:
    return FX_NOTES.get(fx.origin, "")


def cmd_init(args) -> int:
    cfg, db, *_ = _boot(args.config)
    c = db.counts()
    fx = Fx(db, Fetcher(cfg), cfg.fx)
    echo(f"db {cfg.db} · таблицы готовы · {json.dumps(c)}")
    echo(f"курс: 1 RUB = {fx.rates()['uzs_per_rub']:.2f} UZS · {fx_note(fx)}")
    return 0


def cmd_once(args) -> int:
    cfg, db, fetcher, fx, notifier = _boot(args.config)
    total = {"pairs": 0, "fetched": 0, "stored": 0}
    names = [s.name for s in cfg.searches]
    if odd := [n for n in args.search or [] if n not in names]:
        echo(f"Нет такого поиска: {', '.join(odd)}. В настройках есть: {', '.join(names) or '-'}")
        db.close()
        return 2
    for search in cfg.searches:
        if args.search and search.name not in args.search:
            continue
        st = run_search(cfg, db, fetcher, fx, notifier, search)
        print(f"[{search.name}] fetched={st['fetched']} stored={st['stored']} pairs={st['pairs']}"
              f" errors={st['errors']}")
        for k in total:
            total[k] += st[k]
    if fetcher.blocked:
        for host, why in fetcher.blocked.items():
            echo(f"блокировка {host}: {' '.join(why.split())[:160]}")
    echo(f"итог: http {fetcher.stats} · {total}")
    db.close()
    return 0


def cmd_watch(args) -> int:
    cfg, db, fetcher, fx, notifier = _boot(args.config)
    interval = max(MIN_INTERVAL, args.interval)
    echo(f"watch: {len(cfg.searches)} поиск(ов), интервал {interval}s, Ctrl+C остановит")
    try:
        while True:
            for search in cfg.searches:
                try:
                    st = run_search(cfg, db, fetcher, fx, notifier, search)
                except Exception as exc:  # сбой одного прогона не должен останавливать слежение
                    echo(f"{time.strftime('%H:%M:%S')} [{search.name}] сбой: {type(exc).__name__}: {exc}")
                    continue
                print(f"{time.strftime('%H:%M:%S')} [{search.name}] fetched={st['fetched']} "
                      f"pairs={st['pairs']} notified={st['notified']} errors={st['errors']}")
            # при живом боте кнопки разбирает он: getUpdates может читать только один процесс
            if time.time() - float(db.get_meta("bot_alive") or 0) > BOT_ALIVE_SEC:
                notifier.poll_callbacks()
            time.sleep(interval)
    except KeyboardInterrupt:
        echo("стоп")
        return 0


def cmd_fx(args) -> int:
    cfg, db, fetcher, *_ = _boot(args.config, look=True)
    fx = Fx(db, fetcher, cfg.fx)
    r = fx.rates()
    print(json.dumps(r, ensure_ascii=False, indent=2))
    print(f"1 RUB = {r['uzs_per_rub']:.2f} UZS · 1 USD = {r['uzs_per_usd']:.0f} UZS")
    echo(fx_note(fx))
    return 0


def cmd_report(args) -> int:
    cfg, db, *_ = _boot(args.config, look=True)
    rows = db.top_pairs(args.top, args.days)
    if not rows:
        echo("пар нет, сначала запусти: once")
        return 0
    for r in rows:
        print(f"#{r['id']} {r['direction']} {r['margin'] * 100:.0f}% {r['profit_rub']:,.0f} ₽"
              f" score={r['score']:.2f} [{r['status']}]")
        print(f"  buy  {r['buy_title'][:80]}, {r['buy_price']} {r['buy_cur']} {r['buy_city']}")
        print(f"  sell {r['sell_title'][:80]}, {r['sell_price']} {r['sell_cur']} {r['sell_city']}")
    echo(f"всего: {len(rows)}")
    return 0


def cmd_probe(args) -> int:
    cfg, db, fetcher, fx, notifier = _boot(args.config)
    src = args.source
    search = next((s for s in cfg.searches if args.query is None or s.name == args.query), None)
    if search is None and args.query:
        search = Search(name=args.query, query=args.query, direction="both",
                        must_keywords=[args.query.lower()], limit=args.limit)
    if search is None:
        echo("нет подходящего поиска в конфиге")
        return 2
    n = 0
    try:
        for item in fetch_source(src, fetcher, search, Relay(cfg), cfg.avito_channel):
            row = item.to_row()
            row["price_rub"] = fx.to_rub(item.price, item.currency)
            print(json.dumps(row, ensure_ascii=False, default=str)[:400])
            n += 1
            if n >= args.limit:
                break
    except Exception as exc:
        echo(f"{src}: ошибка: {exc}")
    echo(f"{src}: {n} объявл. · http {fetcher.stats} · blocked {fetcher.blocked}")
    return 0 if n else 1


def cmd_demo(args) -> int:
    """Прогон конвейера на фикстурах: без сети видно формат сделок."""
    import tempfile
    from pathlib import Path

    from .engine import pair_direction
    from .normalize import norm_text

    fix = fixtures_dir()
    cfg = config_mod.load(args.config)
    db = Db(Path(tempfile.mkdtemp()) / "demo.sqlite3")
    fetcher = Fetcher(cfg)
    fx = Fx(db, fetcher, {"cache_ttl": 0, "fallback_rub_uzs": 145.0})
    fx._live = lambda: {"USD": 12071.0, "EUR": 12923.0, "RUB": 145.0}  # noqa: SLF001

    for offer in json.loads((fix / "olx_offers.json").read_text(encoding="utf-8"))["data"]:
        it = olx.parse_offer(offer)
        if it:
            db.upsert_listing(it.to_row(), norm_text(it.title), fx.to_rub(it.price, it.currency))
    for it in avito.parse_api(json.loads((fix / "avito_api.json").read_text(encoding="utf-8"))):
        db.upsert_listing(it.to_row(), norm_text(it.title), fx.to_rub(it.price, it.currency))

    notifier = Notifier(None, None, db)
    search = next((s for s in cfg.searches if s.name == args.search), cfg.searches[0])
    for direction, buy_src, sell_src in (("avito2olx", "avito", "olx"),
                                         ("olx2avito", "olx", "avito")):
        print(f"\n=== {direction} ===")
        made = pair_direction(cfg, db, fx, notifier, search, direction, buy_src, sell_src,
                              {"notified": 0})
        echo(f"сделок: {made}")
    echo("\n(данные из фикстур; боевой прогон: once)")
    return 0


def cmd_bot(args) -> int:
    from .bot import run

    cfg, db, fetcher, fx, _ = _boot(args.config)
    return run(cfg, db, fetcher, fx)


def cmd_setup(args) -> int:
    from .setup import autostart, setup, shortcut, yes

    tg = config_mod.load(args.config).notify.get("telegram") or {}
    try:
        code = setup(args.config, tg.get("token_env") or "TG_TOKEN", tg.get("chat_id_env") or "TG_CHAT")
        if args.server:
            return code
        if code == 0 and yes("\nСоздать ярлык для запуска?", True):
            shortcut(args.config)
        if code == 0 and yes("\nЗапускать вместе с системой?", False):
            return autostart(args.config, True)
    except (KeyboardInterrupt, EOFError):
        echo("\nНастройка прервана, продолжить: lohvizor setup")
        return 1
    return code


def cmd_autostart(args) -> int:
    from .setup import autostart

    return autostart(args.config, args.state == "on")


def cmd_shortcut(args) -> int:
    from .setup import shortcut

    return shortcut(args.config)


def running_state(url: str) -> dict:
    """Состояние Lot(h)vizor на этом порту. Пусто, если его там нет."""
    import requests

    try:
        state = requests.get(f"{url}/api/state", timeout=5).json()
        return state if "avito" in state else {}
    except (requests.RequestException, ValueError, TypeError):
        return {}


def already_running(url: str) -> bool:
    return bool(running_state(url))


def stop_running(url: str) -> bool:
    """Попросить работающую копию выключиться и дождаться этого."""
    import requests

    try:
        requests.post(f"{url}/api/shutdown", headers={"X-Lohvizor": "1", "X-Lotvizor": "1"}, timeout=5).raise_for_status()
    except requests.RequestException:
        return False
    deadline = time.monotonic() + STOP_TIMEOUT
    while already_running(url):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.3)
    return True


def cmd_stop(args) -> int:
    url = f"http://{args.host}:{args.port}"
    if not already_running(url):
        echo(f"Lot(h)vizor не запущен: по адресу {url} его нет")
        return 0
    if not stop_running(url):
        echo("Не получилось выключить, попробуй ещё раз")
        return 1
    echo("Lot(h)vizor выключен")
    return 0


def twin(args, own_db: Path) -> str:
    """Адрес уже работающей копии: на этом порту или на другом, но с той же базой. Две копии мешали бы друг другу."""
    url = f"http://{args.host}:{args.port}"
    if already_running(url):
        return url
    if not own_db.exists():
        return ""
    db = Db(own_db)
    other = db.get_meta("page_url") or ""
    db.close()
    return other if other not in ("", url) and running_state(other).get("db") == str(own_db) else ""


def port_taken(host: str, port: int) -> bool:
    import socket

    with socket.socket() as s:
        if os.name != "nt":  # после недавнего выключения порт ещё «остывает»: это не занятый порт
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError as exc:
            return exc.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE))
    return False


def first_copy(args) -> int | None:
    """None: можно запускаться. Иначе код выхода: программа уже открыта или порт занят другой."""
    if url := twin(args, config_mod.load(args.config).db):
        echo(f"Lot(h)vizor уже работает: {url}")
        if not args.no_browser:
            import webbrowser
            webbrowser.open(url)
        return 0
    if port_taken(args.host, args.port):
        echo(f"Порт {args.port} занят другой программой. Укажи другой, например: --port {args.port % 65535 + 1}")
        return 1
    return None


def cmd_launch(args) -> int:
    """Запуск с ярлыка: программа работает в фоне, открывается её окно, а где его нет, браузер."""
    import webbrowser

    from . import window
    from .setup import spawn, start_command

    url = f"http://{args.host}:{args.port}"
    state = running_state(url)
    own_db = str(config_mod.load(args.config).db)
    if state and (state.get("version"), state.get("db")) != (__version__, own_db):
        stop_running(url)  # осталась прошлая версия или копия из другой папки
    if not already_running(url):
        spawn([*start_command(args.config), "--host", args.host, "--port", str(args.port)])
        deadline = time.monotonic() + LAUNCH_TIMEOUT
        while not already_running(url):
            if time.monotonic() > deadline:
                echo(f"не запустилось, причина в {start_command(args.config)[-1]}")
                return 1
            time.sleep(0.5)
    echo(f"Lot(h)vizor работает: {url}\nОкно можно закрыть. Выключить: «Ещё → Выключить» на странице.")
    data = Path(own_db).parent
    if args.check_window:
        return 0 if window.show(url, data, check=True) else 1
    if not window.show(url, data):
        webbrowser.open(window.fresh(url))
    return 0


def cmd_start(args) -> int:
    """Веб-радар и бот одним процессом."""
    import threading

    from .bot import run
    from .server import serve

    url = f"http://{args.host}:{args.port}"
    if (code := first_copy(args)) is not None:  # повторный клик по ярлыку: второй бот и сервер не нужны
        return code
    if args.log:
        Path(args.log).parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(args.log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    cfg, db, fetcher, fx, _ = _boot(args.config)
    tg = cfg.notify.get("telegram") or {}
    if os.environ.get(tg.get("token_env") or "TG_TOKEN"):
        threading.Thread(target=run, args=(cfg, db, fetcher, fx), daemon=True).start()
    else:
        echo("бот не настроен, работает только веб-радар. Настроить: lohvizor setup")
    echo(f"веб-радар: {url} · остановить: Ctrl+C или закрой окно")
    serve(args.config, host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def cmd_ui(args) -> int:
    from .server import serve

    if (code := first_copy(args)) is not None:
        return code
    serve(args.config, host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def fixtures_dir() -> Path:
    """Каталог фикстур: ищем tests/fixtures вверх по дереву (src-layout и плоская копия)."""
    for parent in Path(__file__).resolve().parents:
        cand = parent / "tests" / "fixtures"
        if cand.is_dir():
            return cand
    return Path.cwd() / "tests" / "fixtures"


def translate(parser: argparse.ArgumentParser) -> None:
    """Подсказки --help на языке системы: строки в коде русские, перевод в web/en.json."""
    parser.description = tr(parser.description) if parser.description else parser.description
    parser._positionals.title, parser._optionals.title = tr("что указать"), tr("параметры")
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):  # эти две строки argparse пишет сам и по-английски
            action.help = "показать эту справку и выйти"
        elif isinstance(action, argparse._VersionAction):
            action.help = "показать версию и выйти"
        if action.help and action.help is not argparse.SUPPRESS:
            action.help = tr(action.help)
        if isinstance(action, argparse._SubParsersAction):
            for choice in action._choices_actions:
                choice.help = tr(choice.help) if choice.help else choice.help
            for sub in action.choices.values():
                translate(sub)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lohvizor", description="поиск, сравнение и отслеживание объявлений")
    p.add_argument("--version", action="version", version=f"lohvizor {__version__}")
    p.add_argument("config", nargs="?", default="config.yaml",
                   help="файл настроек (по умолчанию config.yaml)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="создать базу и проверить курс валют").set_defaults(func=cmd_init)
    o = sub.add_parser("once", help="один прогон поисков из конфига и подбор пар")
    o.add_argument("--search", nargs="*", help="только эти поиски (по имени)")
    o.set_defaults(func=cmd_once)
    w = sub.add_parser("watch", help="прогоны по кругу с уведомлениями о новых парах")
    w.add_argument("--interval", type=int, default=300, help="сек между прогонами, минимум 60")
    w.set_defaults(func=cmd_watch)
    sub.add_parser("fx", help="показать курсы валют").set_defaults(func=cmd_fx)
    r = sub.add_parser("report", help="лучшие найденные пары")
    r.add_argument("--top", type=int, default=20, help="сколько пар показать")
    r.add_argument("--days", type=int, default=7, help="за сколько последних дней")
    r.set_defaults(func=cmd_report)
    pr = sub.add_parser("probe", help="проверить, отвечает ли площадка")
    pr.add_argument("source", choices=list(REGISTRY), metavar="source", help="ключ площадки, например olx или avito")
    pr.add_argument("--query", help="имя поиска из конфига или свои слова")
    pr.add_argument("--limit", type=int, default=3, help="сколько объявлений показать")
    pr.set_defaults(func=cmd_probe)
    ui = sub.add_parser("ui", help="веб-приложение радара")
    ui.set_defaults(func=cmd_ui)
    st = sub.add_parser("start", help="веб-радар и Telegram-бот вместе")
    st.add_argument("--log", help="писать вывод в файл")
    st.set_defaults(func=cmd_start)
    la = sub.add_parser("launch", help="запуск в фоне, без окна терминала")
    la.add_argument("--check-window", action="store_true", help=argparse.SUPPRESS)  # проверка сборки
    la.set_defaults(func=cmd_launch)
    sp = sub.add_parser("stop", help="выключить работающую программу")
    sp.set_defaults(func=cmd_stop)
    for web in (ui, st, la, sp):
        web.add_argument("--host", default="127.0.0.1", help="адрес страницы (по умолчанию только этот компьютер)")
        web.add_argument("--port", type=port_number, default=8765, help="порт страницы")
        web.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    se = sub.add_parser("setup", help="настроить бота: токен, чат, автозапуск")
    se.add_argument("--server", action="store_true", help="без вопросов о ярлыке и автозапуске")
    se.set_defaults(func=cmd_setup)
    sub.add_parser("shortcut", help="ярлык для запуска").set_defaults(func=cmd_shortcut)
    au = sub.add_parser("autostart", help="запуск вместе с системой")
    au.add_argument("state", choices=["on", "off"])
    au.set_defaults(func=cmd_autostart)
    sub.add_parser("bot", help="Telegram-бот со свежими объявлениями").set_defaults(func=cmd_bot)
    dm = sub.add_parser("demo", help="прогон на тестовых данных, без сети")
    dm.add_argument("--search", help="имя поиска из конфига")
    dm.set_defaults(func=cmd_demo)
    translate(p)
    return p


def main(argv: list[str] | None = None) -> int:
    from .setup import ensure_config, env_path, load_env

    for stream in (sys.stdout, sys.stderr):  # консоль Windows не всегда UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    given = sys.argv[1:] if argv is None else argv
    if not given or (len(given) == 1 and given[0].endswith((".yaml", ".yml"))):
        # без команды не ругаемся, а показываем, что можно сделать
        parser.print_help()
        echo("\nОткрыть программу: lohvizor start")
        return 0
    args = parser.parse_args(argv)
    if args.cmd in ("init", "setup", "start", "launch", "bot", "autostart", "shortcut", "ui", "demo") \
            and ensure_config(args.config):
        echo(f"создан {args.config}")
    if not Path(args.config).expanduser().exists():
        # вместо длинной трассировки Python: где искали и что сделать
        echo(f"Не найден файл настроек {Path(args.config).expanduser().resolve()}.\n"
             "Запусти программу командой lohvizor start (она создаст настройки) или укажи путь к своему config.yaml.")
        return 1
    load_env(env_path(args.config))
    try:
        return args.func(args)
    except config_mod.ConfigError as exc:  # опечатка в настройках: человеку нужна строка, а не трассировка Python
        echo(str(exc))
        return 1
    except (sqlite3.OperationalError, PermissionError) as exc:
        text = str(exc).lower()
        if "disk is full" in text:
            echo("На диске кончилось место. Освободи немного и повтори")
        elif isinstance(exc, PermissionError) or "unable to open" in text or "readonly" in text:
            echo(f"Не могу записать в папку программы: {exc}.\nРазреши запись в эту папку или укажи в config.yaml другой путь в строке «db».")
        else:
            raise
        return 1


if __name__ == "__main__":
    sys.exit(main())
