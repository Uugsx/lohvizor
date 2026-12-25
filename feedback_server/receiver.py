"""Приёмник сообщений о проблемах: принимает от программы и пересылает автору в закрытый чат Telegram.

Только стандартная библиотека. Ключ бота лежит в файле на сервере, в программе и в репозитории его нет.
Ничего не хранит: ни текстов, ни адресов. В журнал идут только номер сообщения и итог.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PATH = "/v1/lohvizor/report"
MAX_BODY = 3_000_000
MAX_SHOT = 2_000_000
WINDOW, PER_WINDOW, PER_DAY, ALL_DAY = 600, 3, 10, 200   # с одного адреса: 3 за 10 минут и 10 в сутки, всего 200 в сутки
DAY, REPEAT = 86400, 3600
AT_ONCE = 4         # столько сообщений разбираем одновременно, остальным «занято»
PIECE = 2000        # длина одного сообщения: у Telegram предел 4096, эмодзи считаются за два
FIELDS = {"text": 2500, "contact": 120, "error": 500, "trace": 700}
PATTERNS = {"version": r"\d{1,3}(\.\d{1,4}){1,3}((a|b|rc|\.dev|\.post)\d{1,5})?", "system": r"[\w .,()/-]{0,80}", "lang": r"ru|en"}
KNOWN = {*FIELDS, *PATTERNS, "shot", "website"}


class Refuse(Exception):
    def __init__(self, status: int, why: str):
        super().__init__(why)
        self.status = status


def plain(text: str) -> str:
    """Без управляющих символов и знаков, меняющих направление письма."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069]", "", text).strip()


def parse(raw: bytes) -> tuple[dict[str, str], bytes]:
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise Refuse(400, "не JSON") from exc
    if not isinstance(data, dict) or set(data) - KNOWN or not all(isinstance(v, str) for v in data.values()):
        raise Refuse(400, "лишние или неверные поля")
    out = {}
    for name, most in FIELDS.items():
        out[name] = plain(data.get(name, ""))
        if len(out[name]) > most:
            raise Refuse(400, "слишком длинно: " + name)
    for name, rule in PATTERNS.items():
        out[name] = data.get(name, "")
        if not re.fullmatch(rule, out[name]):
            raise Refuse(400, "неверное поле: " + name)
    if len(out["text"]) < 3:
        raise Refuse(400, "пустое сообщение")
    out["website"] = data.get("website", "")
    try:
        shot = base64.b64decode(data.get("shot", ""), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise Refuse(400, "снимок испорчен") from exc
    if shot and (len(shot) > MAX_SHOT or not shot.startswith(b"\xff\xd8\xff")):
        raise Refuse(400, "снимок не подходит")
    return out, shot


class Guard:
    """Ограничение частоты. Всё в памяти, адреса забываются через сутки."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock, self.lock = clock, threading.Lock()
        self.by_ip: dict[str, deque[float]] = {}
        self.all: deque[float] = deque()
        self.seen: dict[str, float] = {}

    def allow(self, ip: str, print_: str) -> bool:
        """False: такое же уже приходило. Слишком часто: отказ."""
        now = self.clock()
        with self.lock:
            for key in [k for k, hits in self.by_ip.items() if now - hits[-1] >= DAY]:
                del self.by_ip[key]
            self.seen = {k: at for k, at in self.seen.items() if now - at < REPEAT}
            while self.all and now - self.all[0] >= DAY:
                self.all.popleft()
            hits = self.by_ip.get(ip, deque())
            while hits and now - hits[0] >= DAY:
                hits.popleft()
            if len(self.all) >= ALL_DAY or len(hits) >= PER_DAY or sum(now - at < WINDOW for at in hits) >= PER_WINDOW:
                raise Refuse(429, "слишком часто")
            hits.append(now)
            self.by_ip[ip] = hits
            self.all.append(now)
            if print_ in self.seen:
                return False
            self.seen[print_] = now
            return True

    def forget(self, print_: str) -> None:
        """Не доставили: повтор того же текста должен пройти."""
        with self.lock:
            self.seen.pop(print_, None)


class Telegram:
    def __init__(self, token: str, chat: str):
        self.base, self.chat = f"https://api.telegram.org/bot{token}/", chat

    def call(self, method: str, body: bytes, kind: str) -> None:
        req = urllib.request.Request(self.base + method, data=body, headers={"Content-Type": kind}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            if not json.loads(r.read(1_000_000)).get("ok"):
                raise OSError("Telegram отказал")

    def text(self, text: str) -> None:
        for i in range(0, len(text), PIECE):
            body = {"chat_id": self.chat, "text": text[i:i + PIECE], "link_preview_options": {"is_disabled": True}}
            self.call("sendMessage", json.dumps(body).encode(), "application/json")

    def shot(self, number: str, data: bytes) -> None:
        edge = secrets.token_hex(16)
        part = f'--{edge}\r\nContent-Disposition: form-data; name="%s"'
        body = ((part % "chat_id") + f"\r\n\r\n{self.chat}\r\n" + (part % "caption") + f"\r\n\r\nСнимок к {number}\r\n"
                + (part % "document") + f'; filename="{number}.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode()
        self.call("sendDocument", body + data + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}")


def letter(number: str, got: dict[str, str]) -> str:
    lines = [f"Проблема {number}", f"Lot(h)vizor {got['version']}, {got['system'] or 'система неизвестна'}, {got['lang']}", "", got["text"]]
    for title, name in (("Ответить", "contact"), ("Ошибка", "error"), ("Где упало", "trace")):
        if got[name]:
            lines += ["", f"{title}: {got[name]}"]
    return "\n".join(lines)


def make_handler(send: Any, guard: Guard) -> type[BaseHTTPRequestHandler]:
    room = threading.BoundedSemaphore(AT_ONCE)

    class Handler(BaseHTTPRequestHandler):
        timeout = 20
        server_version, sys_version = "lohvizor-feedback", ""

        def answer(self, status: int, body: dict[str, Any]) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
            self.close_connection = True

        def take(self) -> dict[str, Any]:
            if self.path != PATH:
                raise Refuse(404, "нет такой страницы")
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                raise Refuse(415, "нужен JSON")
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,8}", size):
                raise Refuse(411, "нужна длина")
            if int(size) > MAX_BODY:
                raise Refuse(413, "слишком большое сообщение")
            got, shot = parse(self.rfile.read(int(size)))
            number = secrets.token_hex(3)
            if got["website"]:  # поле-ловушка: человек его не видит
                return {"ok": True, "id": number}
            # слушаем только 127.0.0.1 за Caddy, последний адрес в списке дописал он
            ip = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or self.client_address[0]
            # вместе с адресом: «поиск не работает» от двух людей это два сообщения, а не повтор
            mark = hashlib.sha256("\0".join((ip, got["contact"], got["text"], got["error"])).encode() + shot).hexdigest()
            if not guard.allow(ip, mark):
                return {"ok": True, "id": number}
            try:
                send.text(letter(number, got))
            except (OSError, ValueError) as exc:
                guard.forget(mark)
                print(f"{number}: не доставлено, {type(exc).__name__}", flush=True)
                raise Refuse(502, "не удалось переслать") from exc
            seen = bool(shot)
            if shot:
                try:
                    send.shot(number, shot)
                except (OSError, ValueError) as exc:  # текст уже дошёл, второй раз его не шлём
                    seen = False
                    print(f"{number}: снимок не доставлен, {type(exc).__name__}", flush=True)
            print(f"{number}: доставлено", flush=True)
            return {"ok": True, "id": number, "shot": seen}

        def do_POST(self) -> None:
            if not room.acquire(blocking=False):
                self.answer(503, {"ok": False, "error": "занято"})
                return
            try:
                self.answer(200, self.take())
            except Refuse as no:
                self.answer(no.status, {"ok": False, "error": str(no)})
            except OSError:  # связь оборвалась
                self.close_connection = True
            finally:
                room.release()

        def log_message(self, format: str, *args: Any) -> None:
            """Адреса в журнал не пишем."""

    return Handler


def main() -> None:
    try:
        token = Path(os.environ["TG_TOKEN_FILE"]).read_text(encoding="utf-8").strip()
        send = Telegram(token, os.environ["TG_CHAT"])
    except (KeyError, OSError) as exc:
        sys.exit(f"нужны TG_TOKEN_FILE и TG_CHAT: {type(exc).__name__}")
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8093"))), make_handler(send, Guard())).serve_forever()


if __name__ == "__main__":
    main()
