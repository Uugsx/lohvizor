"""Проверка страницы: части рядом, каждая со своей программой. `python -m tests.ui.run` или `python -m tests.ui.run night swap`."""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SMOKE = Path(__file__).with_name("smoke.mjs")
START, LIMIT = 30, 180  # сек на запуск программы и на одну часть


def parts() -> list[str]:
    """Список частей берём из самого smoke.mjs: новая попадёт сюда сама."""
    found = re.search(r"const parts = \{([^}]+)\}", SMOKE.read_text(encoding="utf-8"))
    assert found, "в smoke.mjs нет списка частей"
    return [name.strip() for name in found[1].split(",")]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def one(part: str) -> tuple[str, int, str, float]:
    port, began = free_port(), time.monotonic()
    app = subprocess.Popen([sys.executable, "-m", "tests.ui.serve", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:  # ждём готовности, а не угадываем секунды
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).close()
                break
            except OSError:
                if app.poll() is not None or time.monotonic() - began > START:
                    return part, 1, "программа не запустилась", time.monotonic() - began
                time.sleep(0.2)
        try:
            run = subprocess.run(["node", str(SMOKE), str(port), part], capture_output=True, text=True, encoding="utf-8", timeout=LIMIT, check=False)
        except subprocess.TimeoutExpired:
            return part, 1, f"не уложилась в {LIMIT} с", time.monotonic() - began
        return part, run.returncode, run.stdout + run.stderr, time.monotonic() - began
    finally:
        app.kill()
        app.wait()


def main(asked: list[str]) -> int:
    failed = 0
    with ThreadPoolExecutor(max_workers=max(2, min(6, os.cpu_count() or 2))) as pool:
        for part, code, text, spent in pool.map(one, asked or parts()):
            print(f"{'ok' if not code else 'ОШИБКА'} {part} {spent:.0f} с")
            if code:
                failed += 1
                print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
