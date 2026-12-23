"""Канал доставки запросов к Avito через кэш-прокси Google Translate.

Зачем: avito.ru заворачивает IP вне РФ (и большинство публичных прокси) в
страницу «Доступ ограничен: проблема с IP». Внутренний XHR-эндпоинт каталога
`/web/1/js/items` отдаёт то же самое, но через `*.translate.goog` его тянет
гугловый краулер — с российского адреса и без капчи. Ответ — чистый JSON
каталога, ничего парсить из DOM не нужно.

Ограничения канала: чужой кэш (задержка, иногда 400/429), поэтому держим
паузу между запросами и карантин при серии ошибок. Канал — транспорт, а не
истина: при живых прокси его можно выключить (`avito.channel: direct`).
"""

from __future__ import annotations

import threading
import time
from typing import Any

from curl_cffi import requests as curl_requests

RELAY_BASE = "https://www-avito-ru.translate.goog/web/1/js/items"
RELAY_PARAMS = {"_x_tr_sl": "auto", "_x_tr_tl": "ru", "_x_tr_hl": "ru"}
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
COOLDOWN = 180.0
FAIL_LIMIT = 3


class RelayError(RuntimeError):
    pass


class Relay:
    """Транспорт через translate.goog: пауза, карантин, статистика."""

    def __init__(self, cfg: Any):
        avito = getattr(cfg, "avito", {}) or {}
        self.enabled = bool(avito.get("relay", True))
        self.pause = float(avito.get("relay_pause", 1.2) or 0)
        self.timeout = float(avito.get("relay_timeout", 40) or 40)
        self._lock = threading.Lock()
        self._last = 0.0
        self._fails = 0
        self._until = 0.0
        self._local = threading.local()
        self.stats: dict[str, int] = {"ok": 0, "fail": 0}

    # --- состояние ------------------------------------------------------
    def available(self) -> bool:
        return self.enabled and time.monotonic() >= self._until

    def note_ok(self) -> None:
        with self._lock:
            self._fails = 0
            self._until = 0.0
            self.stats["ok"] += 1

    def note_fail(self) -> None:
        with self._lock:
            self._fails += 1
            self.stats["fail"] += 1
            if self._fails >= FAIL_LIMIT:
                self._until = time.monotonic() + COOLDOWN

    # --- транспорт ------------------------------------------------------
    def _session(self) -> Any:
        s = getattr(self._local, "session", None)
        if s is None:
            s = curl_requests.Session(impersonate="chrome")
            self._local.session = s
        return s

    def _throttle(self) -> None:
        with self._lock:
            gap = self.pause - (time.monotonic() - self._last)
            if gap > 0:
                time.sleep(gap)
            self._last = time.monotonic()

    def get_json(self, params: dict[str, Any], retries: int = 3) -> dict[str, Any]:
        if not self.enabled:
            raise RelayError("канал relay выключен")
        last = "нет ответа"
        for attempt in range(retries):
            if not self.available():
                raise RelayError("канал relay в карантине")
            self._throttle()
            try:
                r = self._session().get(RELAY_BASE, params={**RELAY_PARAMS, **params},
                                        headers={"User-Agent": UA,
                                                 "Accept": "application/json",
                                                 "Accept-Language": "ru-RU,ru;q=0.9"},
                                        timeout=self.timeout)
            except Exception as exc:
                # сеть и DNS здесь падают пачками: свежая сессия + пауза перед повтором
                last = f"{type(exc).__name__}: {exc}"
                self._local.session = None
                if attempt < retries - 1:
                    time.sleep(2.0 * (attempt + 1))
                continue
            if r.status_code == 200:
                try:
                    payload = r.json()
                except Exception:
                    last = f"не JSON (HTTP 200, {len(r.text)} байт)"
                else:
                    self.note_ok()
                    return payload
            elif r.status_code in (400, 429, 500, 502, 503):
                last = f"HTTP {r.status_code}"
                if attempt < retries - 1:
                    time.sleep(2.0 * (attempt + 1))
            else:
                last = f"HTTP {r.status_code}"
                if attempt < retries - 1:
                    time.sleep(1.0 * (attempt + 1))
        self.note_fail()
        raise RelayError(f"relay: {last}")
