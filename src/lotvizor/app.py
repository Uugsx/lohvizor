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
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Lotvizor"
    if platform == "darwin":
        return Path.home() / "Library/Application Support/Lotvizor"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "lotvizor"


def old_config() -> Path | None:
    """Настройки копии, поставленной из архива: путь к ним записан в ярлыке и автозапуске."""
    from .setup import autostart_file, shortcut_file

    link = shortcut_file()
    if link.suffix == ".app":
        link = link / "Contents/MacOS/lotvizor"
    for file in (link, autostart_file()):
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
        target = config.parent / "data/lotvizor.sqlite3"
        target.parent.mkdir(exist_ok=True)
        source, copy = sqlite3.connect(db), sqlite3.connect(target)
        try:
            source.backup(copy)  # безопасно и при работающей старой копии
        finally:
            source.close()
            copy.close()
    if (old.parent / ".env").is_file():
        shutil.copy2(old.parent / ".env", config.parent / ".env")
    text = old.read_text(encoding="utf-8")
    # путь к базе мог быть своим: в новой папке она всегда на обычном месте
    text = re.sub(r"(?m)^db:.*$", "db: data/lotvizor.sqlite3", text)
    config.write_text(text, encoding="utf-8")  # последним: сбой выше повторит перенос
    return True


def alert(text: str) -> None:
    """Окно с сообщением: у приложения нет терминала."""
    text = tr(text)
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "Lotvizor", 0x40)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", "on run argv", "-e", "display alert \"Lotvizor\" message (item 1 of argv)",
                            "-e", "end run", text], check=False, capture_output=True)
        else:
            subprocess.run(["notify-send", "Lotvizor", text], check=False, capture_output=True)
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
        alert("Сначала перетащи Lotvizor в папку «Программы», потом открой оттуда.")
        return 1
    if migrate(config):
        shortcut(str(config))  # прежний ярлык теперь открывает приложение
        if autostart_file().exists():
            autostart(str(config), True, now=False)
    elif sys.platform.startswith("linux") and not shortcut_file().exists():
        shortcut(str(config))
    code = cli.main([str(config), "launch"])
    if code:
        alert(f"Программа не запустилась. Подробности в файле {config.parent / 'data' / 'lotvizor.log'}")
    return code
