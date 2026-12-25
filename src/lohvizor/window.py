"""Своё окно программы вместо вкладки браузера: та же страница, движок берём из системы.

Окно живёт отдельно от фоновой программы: закрыл его, а бот продолжает следить.
Где окно открыть нечем (Linux, старая Windows без WebView2), остаётся обычный браузер.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .i18n import echo

TITLE = "Lot(h)vizor"
SIZE, SMALLEST = (1240, 860), (420, 520)
LOOK_AGAIN = 2.0      # сек между проверками, работает ли программа
GONE = 3              # столько отказов подряд: программу выключили, окну показывать нечего
CHECK_TIMEOUT = 60.0  # сборка на чужой машине открывает первое окно небыстро
BYE = 4.0             # сек, чтобы прочитать «Lot(h)vizor выключен»
WEBVIEW2_MAJOR = 86   # первая выпущенная версия движка
DOTNET_462 = 394802   # номер выпуска .NET 4.6.2 в реестре
_DOTNET = r"Microsoft\NET Framework Setup\NDP\v4\Full"
_WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def has_webview2(platform: str = sys.platform) -> bool:
    """Без WebView2 или .NET 4.6.2 библиотека молча берёт движок Internet Explorer, страница в нём не работает.

    Смотрим те же ключи реестра, что и она, иначе обещали бы окно там, где его не будет."""
    if platform != "win32":
        return False
    from importlib import import_module
    from platform import machine

    winreg: Any = import_module("winreg")  # есть только на Windows

    def read(root: str, path: str, name: str) -> str:
        try:
            with winreg.OpenKey(getattr(winreg, root), rf"SOFTWARE\{path}") as key:
                return str(winreg.QueryValueEx(key, name)[0])
        except OSError:
            return "0"

    if int(read("HKEY_LOCAL_MACHINE", _DOTNET, "Release")) < DOTNET_462:
        return False
    shared = _WEBVIEW2 if machine() == "x86" else rf"WOW6432Node\{_WEBVIEW2}"
    found = (read("HKEY_CURRENT_USER", _WEBVIEW2, "pv"), read("HKEY_LOCAL_MACHINE", shared, "pv"))
    return any(int(v.split(".")[0] or 0) >= WEBVIEW2_MAJOR for v in found)


def possible(platform: str = sys.platform) -> bool:
    """LOHVIZOR_BROWSER=1 возвращает прежнее поведение: страница в браузере."""
    if os.environ.get("LOHVIZOR_BROWSER"):
        return False
    return platform == "darwin" or (platform == "win32" and has_webview2())


def raise_open() -> bool:
    """Windows: окно уже открыто, показываем его, а не второе. На Mac это делает сама система."""
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    found = ctypes.c_void_p(user32.FindWindowW(None, TITLE))
    if not found.value:
        return False
    user32.ShowWindow(found, 9)  # SW_RESTORE: могло быть свёрнуто
    return bool(user32.SetForegroundWindow(found))


def fresh(url: str) -> str:
    """Адрес с номером версии: по прежнему адресу окно после обновления открыло бы запомненную старую страницу."""
    return f"{url}/?v={__version__}"


def alive(url: str) -> bool:
    """Только отказ в соединении значит, что программы нет: занятая поиском отвечает не сразу."""
    at = urlsplit(url)
    try:
        socket.create_connection((at.hostname or "127.0.0.1", at.port or 80), timeout=5).close()
    except ConnectionRefusedError:
        return False
    except OSError:
        return True
    return True


def follow(url: str, close, closed: threading.Event) -> None:
    """Закрыть окно, когда программу выключили или её сменила новая версия."""
    misses = 0
    while not closed.wait(LOOK_AGAIN):
        misses = 0 if alive(url) else misses + 1
        if misses >= GONE:
            time.sleep(BYE)
            close()
            return


def show(url: str, data: Path, check: bool = False) -> bool:
    """Показать окно и ждать закрытия. False: окна нет, открывай браузер. check: открыть, убедиться и закрыть."""
    if not possible():
        return False
    if not check and raise_open():
        return True
    shown, works = threading.Event(), False
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True  # «Скачать таблицей»
        view = webview.create_window(TITLE, fresh(url), width=SIZE[0], height=SIZE[1], min_size=SMALLEST, text_select=True)
        closed = threading.Event()
        view.events.closed += closed.set
        view.events.loaded += shown.set

        def beside() -> None:
            nonlocal works
            if check:
                # «загрузилось» приходит и на странице ошибки: смотрим, что это наша страница
                works = shown.wait(CHECK_TIMEOUT) and bool(view.evaluate_js("document.querySelectorAll('.tab').length"))
                view.destroy()
            else:
                follow(url, view.destroy, closed)

        # private_mode=False: недавние запросы и выбор на странице должны пережить закрытие
        webview.start(beside, private_mode=False, storage_path=str(data / "window"))
    except Exception as exc:  # без окна программа остаётся рабочей: откроем браузер
        echo(f"окно не открылось: {type(exc).__name__}: {exc}")
        return shown.is_set() and not check
    return works if check else True
