"""Вышла ли новая версия. Сообщаем и даём ссылку, а ставит её upgrade.py, только по кнопке.

У GitHub спрашиваем только номер последнего выпуска. О пользователе ничего не отправляем.
"""
from __future__ import annotations

import json
import platform
import re
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import requests

from . import __version__, upgrade
from .db import Db
from .i18n import echo

LATEST = "https://api.github.com/repos/Uugsx/lohvizor/releases/latest"
PAGE = "https://github.com/Uugsx/lohvizor/releases"
AGAIN = 86400       # спрашиваем раз в сутки
BY_HAND = 20        # кнопкой можно чаще, но не чаще, чем раз в столько секунд: GitHub не любит частых вопросов
AFTER_FAIL = 3600   # не ответили: через час, а не при каждом открытии страницы
TICK = 1800
TIMEOUT = 8


def number(text: str) -> tuple[int, ...]:
    """«v1.4.0» → (1, 4, 0). Пусто, если это не номер версии."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){1,3})(?:\+[\w.]+)?", text.strip())
    return tuple(int(x) for x in m[1].split(".")) if m else ()


def file_name(system: str = sys.platform, machine: str | None = None) -> str:
    """Имя файла выпуска для этой системы."""
    if system == "win32":
        return "Lohvizor-Setup.exe"
    if system == "darwin":
        return "Lohvizor-Apple-Silicon.dmg" if (machine or platform.machine()) == "arm64" else "Lohvizor-Intel.dmg"
    if system == "android":
        return "Lohvizor-Android.apk"
    return "Lohvizor-x86_64.AppImage"


def latest() -> dict[str, str]:
    """Последний выпуск: номер и ссылка на файл. Ссылкам не с нашей страницы не верим."""
    r = requests.get(LATEST, timeout=TIMEOUT, headers={"Accept": "application/vnd.github+json", "User-Agent": "Lohvizor"})
    r.raise_for_status()
    data = r.json()
    tag = str(data.get("tag_name") or "")
    if not number(tag):
        raise ValueError(f"непонятный номер версии: {tag[:40]!r}")
    want = file_name()
    asset: dict[str, Any] = next((a for a in data.get("assets") or [] if a.get("name") == want), {})
    if not asset and want.endswith(".apk"):  # файл для телефона кладут в выпуск позже остальных: пока его нет, и звать некуда
        return {"version": "", "file": "", "page": ""}
    link = str(asset.get("browser_download_url") or "")
    page = f"{PAGE}/tag/{tag}"
    ours = link.startswith(PAGE + "/download/")
    out = {"version": tag.lstrip("v"), "file": link if ours else page, "page": page}
    sha = re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest") or ""))
    return {**out, "sha": sha[1]} if ours and sha else out


def enabled(db: Db) -> bool:
    return db.get_meta("update_off") != "1"


def state(db: Db, ask: bool = True, by_hand: bool = False) -> dict[str, Any]:
    """Что показать странице. ask: спросить GitHub, если давно не спрашивали. by_hand: человек нажал кнопку, спросить сейчас."""
    on = enabled(db)
    known = json.loads(db.get_meta("update") or "{}")
    now = time.time()
    quiet = BY_HAND if by_hand and known.get("wait") == AGAIN else 0 if by_hand else known.get("wait", 0)
    if (by_hand or on and ask) and not 0 <= now - known.get("asked", 0) < quiet:
        try:
            known = {**latest(), "asked": now, "wait": AGAIN}
        except (requests.RequestException, ValueError, AttributeError) as exc:  # нет сети: не повод мешать человеку
            echo(f"новую версию проверить не удалось: {type(exc).__name__}")
            known = {**known, "asked": now, "wait": AFTER_FAIL}
        db.set_meta("update", json.dumps(known))
    fresh = (on or by_hand) and number(known.get("version", "")) > number(__version__)
    return {"can": bool(on and fresh and known.get("sha") and upgrade.target()), "on": on, "stuck": bool(fresh and upgrade.stuck(db.path.parent)), "current": __version__, "version": known.get("version", "") if fresh else "",
            "file": known.get("file", "") if fresh else "", "page": known.get("page", "") if fresh else "",
            "failed": known.get("wait") == AFTER_FAIL, "hidden": fresh and db.get_meta("update_skip") == known["version"]}


def tick(db: Db, say: Callable[[str], None]) -> bool:
    """Написать в Telegram о новой версии, об одной и той же только раз."""
    now = state(db)
    if not now["version"] or now["hidden"] or db.get_meta("update_told") == now["version"]:
        return False
    say(f"Вышла новая версия Lot(h)vizor: {now['version']}\nСкачать: {now['file']}\nПоставь поверх старой, настройки и база сохранятся.")
    db.set_meta("update_told", now["version"])
    return True


def watch(db: Db, say: Callable[[str], None], stop: threading.Event) -> None:
    while not stop.wait(TICK):
        try:
            tick(db, say)
        except Exception as exc:  # проверка версии не должна ронять бота
            echo(f"о новой версии не сообщил: {type(exc).__name__}: {exc}")
