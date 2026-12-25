"""Точка входа на телефоне: сервер программы внутри приложения, видит его только своё окно."""
from __future__ import annotations

import os
import secrets
import socket
import threading
from pathlib import Path

PORT = 8765  # постоянный: выбор на странице браузер хранит отдельно для каждого порта
_lock = threading.Lock()
_running: tuple[threading.Thread, int, str] | None = None


def _listen() -> socket.socket:
    """Занимаем порт сами и до показа окна: чужое приложение на нём ключа не получит."""
    for port in (PORT, 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            sock.listen(128)
        except OSError:
            sock.close()
            if not port:
                raise
            continue
        return sock
    raise OSError("нет свободного порта")


def start(files: str, lang: str, zone: str) -> list[str]:
    """Запустить программу, если ещё не работает. Возвращает адрес страницы и ключ."""
    global _running
    with _lock:
        if _running is None or not _running[0].is_alive():
            os.environ["LANG"] = f"{lang}.UTF-8"
            os.environ["TZ"] = zone
            from lohvizor import server, setup

            config = Path(files) / "lohvizor" / "config.yaml"
            setup.ensure_config(config)
            setup.load_env(setup.env_path(config))
            sock, key = _listen(), secrets.token_urlsafe(32)
            port = sock.getsockname()[1]
            thread = threading.Thread(target=server.serve, name="lohvizor", daemon=True, kwargs={
                "cfg_path": str(config), "port": port, "open_browser": False, "key": key, "sock": sock})
            thread.start()
            _running = (thread, port, key)
        _, port, key = _running
        return [f"http://127.0.0.1:{port}", key]
