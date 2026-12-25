"""Подключить бота к приёмнику. Запускать на сервере: sudo python3 setup.py

Ключ вводится здесь, на экране не виден и хранится только в файле на сервере.
"""
from __future__ import annotations

import getpass
import grp
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HOME = Path("/etc/lohvizor-feedback")
GROUP = "lohvizor-feedback"
WAIT = 300
PAUSE = 3


def ask(token: str, method: str, **body: Any) -> Any:
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())["result"]


def find_chat(token: str) -> dict[str, Any] | None:
    """Ждём, пока владелец напишет боту слово-проверку: чужое сообщение за чат владельца не примем."""
    word = os.urandom(3).hex()
    print(f"\nТеперь напиши боту в Telegram, лично или в закрытой группе с ним, вот это:\n\n    /start {word}\n\nЖду до пяти минут…", flush=True)
    offset, until = 0, time.monotonic() + WAIT
    while time.monotonic() < until:
        try:
            news = ask(token, "getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
        except urllib.error.HTTPError:
            raise  # ключ не подошёл или бот занят: ждать нечего
        except (OSError, ValueError):
            time.sleep(PAUSE)  # связь моргнула: ждём дальше, а не начинаем сначала
            continue
        for up in news:
            offset = up["update_id"] + 1
            msg = up.get("message") or {}
            if word in str(msg.get("text", "")):
                ask(token, "getUpdates", offset=offset, timeout=0)
                return msg["chat"]
    return None


def save(path: Path, text: str) -> None:
    fresh = path.with_suffix(".new")
    fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    os.chown(fresh, 0, grp.getgrnam(GROUP).gr_gid)
    fresh.chmod(0o640)
    fresh.replace(path)


def main() -> None:
    if os.geteuid() != 0:
        sys.exit("Запусти от администратора: sudo python3 setup.py")
    token = getpass.getpass("Вставь ключ бота от @BotFather и нажми Enter (на экране он не появится): ").strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", token):
        sys.exit("Это не похоже на ключ бота. Запусти ещё раз.")
    try:
        me = ask(token, "getMe")
        if ask(token, "getWebhookInfo").get("url"):
            sys.exit("Этот бот уже занят другой программой. Создай для отзывов отдельного.")
        print(f"Бот @{me['username']} найден.")
        chat = find_chat(token)
        if not chat:
            sys.exit("Не дождался сообщения. Запусти ещё раз.")
        ask(token, "sendMessage", chat_id=chat["id"], text="Готово. Сюда будут приходить сообщения о проблемах из Lot(h)vizor.")
    except urllib.error.HTTPError as exc:  # адрес с ключом в текст ошибки не попадает
        sys.exit("Telegram не принял ключ." if exc.code in (401, 404) else
                 "Этот бот уже занят другой программой. Создай отдельного." if exc.code == 409 else f"Telegram ответил ошибкой {exc.code}.")
    except (OSError, ValueError, KeyError):
        sys.exit("Telegram не отвечает. Попробуй позже.")
    save(HOME / "token", token)
    save(HOME / "env", f"TG_CHAT={int(chat['id'])}")
    subprocess.run(["systemctl", "enable", "--quiet", "lohvizor-feedback"], check=True)
    subprocess.run(["systemctl", "restart", "lohvizor-feedback"], check=True)
    time.sleep(2)
    up = subprocess.run(["systemctl", "is-active", "--quiet", "lohvizor-feedback"]).returncode == 0
    print("Всё работает, приёмник запущен." if up else "Приёмник не запустился: journalctl -u lohvizor-feedback")


if __name__ == "__main__":
    main()
