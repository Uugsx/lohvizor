"""Английский язык: русские строки остаются в коде, перевод лежит в web/en.json.

Словарь общий для страницы и бота. «{}» в ключе означает любую подстановку, части через « · »
переводятся отдельно. Чего нет в словаре, остаётся как есть: названия товаров не трогаем.
"""
from __future__ import annotations

import json
import locale
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

WORDS = Path(__file__).parent / "web" / "en.json"
RUSSIAN = ("ru", "uk", "be", "kk", "ky", "uz", "tg", "hy")  # тем, кому русский привычнее английского
_CYRILLIC = re.compile("[а-яё]", re.I)
SIGNS = {"сум": "UZS", "сомони": "TJS", "сом": "KGS", "грн": "UAH"}
_MONEY = re.compile(r"(?<=\d )(сум|сомони|сом|грн)\b")
_WRAP = re.compile(r"^(<(b|i)>)(.*)(</\2>)(.*)$")
_LEAD = re.compile(r"^([^\w«<{]+)(.+)$")


@lru_cache(maxsize=1)
def words() -> tuple[dict[str, str], list[tuple[re.Pattern[str], str]]]:
    table: dict[str, str] = json.loads(WORDS.read_text(encoding="utf-8"))
    rules = [(re.compile("(.+?)".join(map(re.escape, key.split("{}")))), value)
             for key, value in sorted(table.items(), key=lambda kv: -len(kv[0])) if "{}" in key]
    return table, rules


def _line(text: str) -> str:
    if not _CYRILLIC.search(text):
        return text
    table, rules = words()
    core = text.strip()
    if core in table:
        return text.replace(core, table[core])
    for rx, value in rules:
        m = rx.fullmatch(core)
        if m:
            for part in m.groups():
                value = value.replace("{}", table.get(part, part), 1)
            return value
    if " · " in core:
        return " · ".join(map(_line, core.split(" · ")))
    m = _WRAP.match(core)
    if m:
        return m[1] + _line(m[3]) + m[4] + _line(m[5])
    m = _LEAD.match(core)
    return m[1] + _line(m[2]) if m else text


def english(text: str) -> str:
    out = "\n".join(map(_line, text.split("\n")))
    return _MONEY.sub(lambda m: SIGNS[m[0]], out)


def system_lang() -> str:
    name = os.environ.get("LC_ALL") or os.environ.get("LANG") or locale.getlocale()[0] or ""
    return "ru" if name.lower().startswith((*RUSSIAN, "russian")) else "en"


def tr(text: str) -> str:
    return english(text) if system_lang() == "en" else text


def echo(*parts: Any, **kw: Any) -> None:
    """print на языке системы."""
    print(tr(" ".join(map(str, parts))), **kw)


def english_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Тексты и кнопки сообщения Telegram, остальное без изменений."""
    out = dict(payload)
    for key in ("text", "caption"):
        if out.get(key):
            out[key] = english(out[key])
    markup = out.get("reply_markup") or {}
    if "inline_keyboard" in markup:
        out["reply_markup"] = {**markup, "inline_keyboard": [
            [{**b, "text": english(b["text"])} for b in row] for row in markup["inline_keyboard"]]}
    if "commands" in out:
        out["commands"] = [{**c, "description": english(c["description"])} for c in out["commands"]]
    return out
