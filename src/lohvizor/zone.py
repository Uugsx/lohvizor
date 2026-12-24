"""Страна по часовому поясу компьютера: пока страницу не открывали, бот больше ни от чего её не узнает."""
from __future__ import annotations

import os
import sys

ZONES = {
    "Asia/Tashkent": "UZ", "Asia/Samarkand": "UZ", "Asia/Bishkek": "KG", "Asia/Yerevan": "AM", "Asia/Dushanbe": "TJ", "Asia/Tbilisi": "GE",
    **{f"Asia/{c}": "KZ" for c in ("Almaty", "Qyzylorda", "Qostanay", "Aqtobe", "Aqtau", "Atyrau", "Oral")},
    "Europe/Kiev": "UA", "Europe/Kyiv": "UA", "Europe/Warsaw": "PL", "Europe/Bucharest": "RO", "Europe/Sofia": "BG", "Europe/Lisbon": "PT",
    "Europe/Berlin": "DE", "Europe/Prague": "CZ", "Europe/Budapest": "HU",
}
# Windows называет пояса по-своему; Казахстан и Ташкент там с 2024 года в разных строках
WINDOWS = {"West Asia Standard Time": "UZ", "Central Asia Standard Time": "KG", "Qyzylorda Standard Time": "KZ", "Caucasus Standard Time": "AM",
           "Georgian Standard Time": "GE", "FLE Standard Time": "UA", "Central European Standard Time": "PL"}


def name() -> str:
    """Пояс системы: «Asia/Tashkent» либо имя Windows."""
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation") as key:
                return str(winreg.QueryValueEx(key, "TimeZoneKeyName")[0])
        except OSError:
            return ""
    if os.environ.get("TZ"):
        return os.environ["TZ"].lstrip(":")
    try:
        return os.readlink("/etc/localtime").partition("zoneinfo/")[2]
    except OSError:
        return ""


def country() -> str:
    """Код страны или пусто, если пояс ничего не говорит."""
    here = name()
    return ZONES.get(here) or WINDOWS.get(here, "")
