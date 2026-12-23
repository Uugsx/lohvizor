"""Готовое приложение: двойной щелчок без Python и терминала.

Данные лежат в личной папке пользователя, поэтому обновление программы их не трогает.
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from .i18n import tr

_CONFIG = re.compile(r"(?:[A-Za-z]:\\|/)[^\"'<>\0\r\n]*?config\.yaml")


def home_dir(platform: str = sys.platform) -> Path:
    if platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Lohvizor"
    if platform == "darwin":
        return Path.home() / "Library/Application Support/Lohvizor"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "lohvizor"


def former(path: Path) -> Path:
    """Тот же файл под прежним именем: до версии 1.5.0 программа называлась Lotvizor."""
    return path.with_name(path.name.replace("lohvizor", "lotvizor").replace("Lohvizor", "Lotvizor").replace("Lot(h)vizor", "Lotvizor"))


def old_config() -> Path | None:
    """Настройки копии, поставленной из архива: путь к ним записан в ярлыке и автозапуске."""
    from .setup import autostart_file, shortcut_file

    before = former(home_dir()) / "config.yaml"
    if before.is_file() and before.parent != home_dir():
        return before
    link = shortcut_file()
    links = [link / "Contents/MacOS/lohvizor", former(link) / "Contents/MacOS/lotvizor"] if link.suffix == ".app" else [link, former(link)]
    for file in (*links, autostart_file(), former(autostart_file())):
        if not file.is_file():
            continue
        data = file.read_bytes()
        for text in (data.decode("utf-8", "ignore"), data.decode("utf-16", "ignore"),
                     data[1:].decode("utf-16-le", "ignore"), data.decode("utf-16-le", "ignore")):
            for found in _CONFIG.findall(text):
                path = Path(found)
                if path.is_file() and path.parent != home_dir():
                    return path
    return None


def migrate(config: Path) -> bool:
    """Первый запуск приложения: скопировать настройки, токен и базу. Старая папка остаётся целой."""
    from . import config as config_mod

    old = old_config()
    if config.exists() or not old:
        return False
    config.parent.mkdir(parents=True, exist_ok=True)
    db = config_mod.load(old).db
    if db.is_file():
        target = config.parent / "data/lohvizor.sqlite3"
        target.parent.mkdir(exist_ok=True)
        source, copy = sqlite3.connect(db), sqlite3.connect(target)
        try:
            source.backup(copy)  # безопасно и при работающей старой копии
        finally:
            source.close()
            copy.close()
    if (db.parent / "window").is_dir():  # выбор на странице: тема, валюта, недавние запросы
        shutil.copytree(db.parent / "window", config.parent / "data/window", dirs_exist_ok=True)
    if (old.parent / ".env").is_file():
        shutil.copy2(old.parent / ".env", config.parent / ".env")
    text = old.read_text(encoding="utf-8")
    # путь к базе мог быть своим: в новой папке она всегда на обычном месте
    text = re.sub(r"(?m)^db:.*$", "db: data/lohvizor.sqlite3", text)
    config.write_text(text, encoding="utf-8")  # последним: сбой выше повторит перенос
    return True


def retire() -> bool:
    """Убрать автозапуск и ярлык прежнего имени, чтобы не работали две программы. True, если автозапуск был."""
    from .setup import SERVICE, _run, autostart_file, shortcut_file

    auto, link = former(autostart_file()), former(shortcut_file())
    had = auto != autostart_file() and auto.is_file()
    if had:
        if sys.platform == "darwin":
            _run("launchctl", "bootout", f"gui/{os.getuid()}/{SERVICE.replace('lohvizor', 'lotvizor')}")
        elif sys.platform.startswith("linux"):
            _run("systemctl", "--user", "disable", "--now", "lotvizor")
        auto.unlink(missing_ok=True)
    if link != shortcut_file():
        if (link / "Contents/MacOS/lotvizor").is_file():
            shutil.rmtree(link, ignore_errors=True)
        elif link.is_file():
            link.unlink()
    return had


def alert(text: str) -> None:
    """Окно с сообщением: у приложения нет терминала."""
    text = tr(text)
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "Lot(h)vizor", 0x40)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", "on run argv", "-e", "display alert \"Lot(h)vizor\" message (item 1 of argv)",
                            "-e", "end run", text], check=False, capture_output=True)
        else:
            subprocess.run(["notify-send", "Lot(h)vizor", text], check=False, capture_output=True)
    except OSError:
        print(text)


def main() -> int:
    from . import cli
    from .setup import autostart, autostart_file, shortcut, shortcut_file

    if "LD_LIBRARY_PATH_ORIG" in os.environ:  # иначе браузер возьмёт библиотеки из сборки
        os.environ["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
    elif getattr(sys, "frozen", False):
        os.environ.pop("LD_LIBRARY_PATH", None)
    config = home_dir() / "config.yaml"
    if len(sys.argv) > 1:
        own = sys.argv[1:]
        return cli.main(own if own[0].endswith((".yaml", ".yml")) or own[0].startswith("-") else [str(config), *own])
    if sys.platform == "darwin" and sys.executable.startswith(("/Volumes/", "/private/var/folders/")):
        alert("Сначала перетащи Lot(h)vizor в папку «Программы», потом открой оттуда.")
        return 1
    if migrate(config):
        had = retire()
        shortcut(str(config))  # прежний ярлык теперь открывает приложение
        if had or autostart_file().exists():
            autostart(str(config), True, now=False)
    elif sys.platform.startswith("linux") and not shortcut_file().exists():
        shortcut(str(config))
    code = cli.main([str(config), "launch"])
    if code:
        alert(f"Программа не запустилась. Подробности в файле {config.parent / 'data' / 'lohvizor.log'}")
    return code
