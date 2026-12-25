"""«Сообщить о проблеме»: собрать, показать человеку и отправить автору только по его кнопке.

Уходит ровно то, что показано перед отправкой. Ключи, адреса страниц, запросы и личные папки вырезаются.
"""
from __future__ import annotations

import base64
import binascii
import platform
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from . import __version__

RECEIVER = "https://lohvizor.jackdaw-mail.pro/v1/lohvizor/report"  # приёмник автора (feedback_server); если пусто, предлагаем GitHub
ISSUES = "https://github.com/Uugsx/lohvizor/issues/new"
MAX_SHOT = 2_000_000
LOG_TAIL = 65536
_NUMBER = re.compile(r"\+?\d[\d ()\u00a0-]{8,}\d")
MAX_LINK = 7500     # длиннее GitHub не откроет
TIMEOUT = 40

SECRET = re.compile(r"\d{6,}:[A-Za-z0-9_-]{20,}|(?:gh[a-z]_|github_pat_|sk-|xox)[\w-]{10,}|(?<![\w-])(?=[\w-]*\d)[A-Za-z0-9_-]{32,}(?![\w-])")
HOME = re.compile(r"(?:/Users|/home)/[^/\s:\"']+|[A-Za-z]:\\+Users\\+[^\\\s:\"']+")


def clean(text: str) -> str:
    """Слова самого человека: убираем только ключи и имя его папки."""
    home = str(Path.home())
    if len(home) > 3:
        text = text.replace(home, "~")
    return HOME.sub("~", SECRET.sub("[ключ]", text)).strip()


def clean_error(text: str, hide: list[str]) -> str:
    """Текст ошибки: ещё и запросы, почта, телефоны и адреса страниц."""
    for word in sorted({w.strip() for w in hide if len(w.strip()) > 1}, key=len, reverse=True):
        text = re.sub(re.escape(word), "[запрос]", text, flags=re.I)
    text = re.sub(r"([a-z][a-z0-9+.-]*://)(?:[^/\s@]*@)?([^/\s?#]+)[^\s\"'»)]*", r"\1\2", text)
    text = re.sub(r"«[^»]*»", "«…»", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[почта]", clean(text))
    # дата «2026-12-24 10:15» не телефон
    return _NUMBER.sub(lambda m: m[0] if re.match(r"(?:19|20)\d\d-\d\d-\d\d(?!\d)", m[0]) else "[номер]", text)


def trace(log: Path) -> str:
    """Последний сбой из журнала: только место в коде и вид ошибки, без её текста."""
    try:
        with log.open("rb") as f:
            f.seek(max(0, log.stat().st_size - LOG_TAIL))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    last = tail.rpartition("Traceback (most recent call last)")
    if not last[1]:
        return ""
    where = re.findall(r'File "[^"\n]*[/\\]lohvizor[/\\]([\w/\\]+\.py)", line (\d+)', last[2])
    kind = re.search(r"^([A-Za-z_][\w.]*(?:Error|Exception|Timeout|Interrupt|Exit))\b", last[2], re.M)
    return "\n".join([f"{f}:{n}" for f, n in where[-6:]] + ([kind[1]] if kind else []))[:700]


def system() -> str:
    name = f"macOS {platform.mac_ver()[0]}" if sys.platform == "darwin" else f"{platform.system()} {platform.release()}"
    return re.sub(r"[^\w .,()/-]", "", f"{name} {platform.machine()}")[:80]


def plain_version(version: str) -> str:
    """«1.7.0rc1» -> «1.7.0»: приёмник понимает только числа, без этого сообщение из пробной сборки не уходит."""
    m = re.match(r"\d{1,3}(?:\.\d{1,4}){1,3}", version)
    return m[0] if m else "0.0"


def build(text: str, contact: str, error: str, hide: list[str], lang: str, log: Path, details: bool) -> dict[str, str]:
    """То, что увидит человек и что уйдёт. details: приложить ошибку и место сбоя."""
    return {"text": clean(text)[:2500], "contact": contact.strip()[:120], "version": plain_version(__version__), "system": system(),
            "lang": "en" if lang == "en" else "ru",
            "error": clean_error(error, hide)[:500] if details else "", "trace": trace(log) if details else ""}


def picture(shot: str) -> str:
    """Снимок со страницы, уже пережатый в JPEG. Пусто, если его нет."""
    if not shot:
        return ""
    try:
        raw = base64.b64decode(shot, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Снимок не прочитался, выбери другой") from exc
    if len(raw) > MAX_SHOT or not raw.startswith(b"\xff\xd8\xff"):
        raise ValueError("Снимок не подходит, выбери другой")
    return shot


def issue(body: dict[str, str]) -> str:
    """Готовая заявка на GitHub. Её видят все, поэтому без контакта и снимка."""
    text = body["text"]
    while True:
        parts = [text, f"Lot(h)vizor {body['version']}, {body['system']}"]
        parts += [f"```\n{body[k].replace('```', '')}\n```" for k in ("error", "trace") if body[k]]
        link = f"{ISSUES}?title={quote(text.splitlines()[0][:70] if text else '')}&body={quote(chr(10).join([parts[0], '', *parts[1:]]))}"
        if len(link) <= MAX_LINK or not text:
            return link
        text = text[:int(len(text) * .8)]


def send(body: dict[str, str], shot: str) -> dict[str, Any]:
    """Отправить приёмнику. Не вышло: ссылка на GitHub с готовым текстом."""
    failed = {"ok": False, "why": "off", "issue": issue(body)}
    if not RECEIVER.startswith("https://"):
        return failed
    try:
        r = requests.post(RECEIVER, json={**body, "shot": shot} if shot else body, timeout=TIMEOUT, allow_redirects=False,
                          headers={"User-Agent": "Lohvizor"})
        got = r.json() if r.status_code == 200 else {}
    except (requests.RequestException, ValueError):
        return {**failed, "why": "net"}
    if got.get("ok") is True:
        return {"ok": True, "id": re.sub(r"[^0-9a-f]", "", str(got.get("id")))[:12], "shot": bool(got.get("shot"))}
    return {**failed, "why": {429: "often", 400: "bad", 413: "bad"}.get(r.status_code, "net")}
