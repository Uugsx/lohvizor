from __future__ import annotations

import itertools
import random
import threading
import time
from typing import Any
from urllib.parse import urlsplit

from curl_cffi import requests as curl_requests

from .config import Config

BLOCKED_STATUS = {403, 429, 439}
RETRY_STATUS = {408, 425, 500, 502, 503, 504, 520, 521, 522, 524}  # временные сбои, есть смысл повторить
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


MAX_RETRY_AFTER = 30.0  # сек: дольше в одном запросе не ждём, лучше сдаться и повторить в следующий обход
IFACE_V4 = "0.0.0.0"    # принудительный IPv4: curl тогда не пробует неработающий AAAA


def retry_after(response: Any) -> float | None:
    """Сколько площадка просит подождать (заголовок Retry-After в секундах), не дольше MAX_RETRY_AFTER."""
    try:
        value = float((getattr(response, "headers", None) or {}).get("Retry-After") or 0)
    except (TypeError, ValueError):
        return None  # дату вместо секунд не разбираем: остаётся обычная пауза
    return min(value, MAX_RETRY_AFTER) if value > 0 else None


class HostRateLimiter:
    """Бережёт площадку: минимальный интервал на хост.

    Очередь своя у каждого хоста: пока один поток ждёт avito.ru, другие спокойно
    ходят на olx.uz. Под замком только бронь слота, спим уже без замка.
    """

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._next: dict[str, float] = {}
        self._lock = threading.Lock()

    def reserve(self, host: str) -> float:
        """Бронирует ближайший свободный слот хоста и возвращает, сколько до него ждать."""
        gap = self._cfg.host_rate(host)
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next.get(host, 0.0))
            self._next[host] = slot + gap + (random.uniform(0, 0.25) if gap > 0 else 0.0)
        return slot - now

    def wait(self, host: str) -> None:
        delay = self.reserve(host)
        if delay > 0:
            time.sleep(delay)


class Fetcher:
    """HTTP-слой: TLS-отпечаток браузера, ротация прокси, ретраи, лимитер."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._limiter = HostRateLimiter(cfg)
        self._proxies = cfg.proxies
        self._cycle = itertools.cycle(self._proxies) if self._proxies else None
        self._bad: dict[str, float] = {}
        self._local = threading.local()
        self.blocked: dict[str, str] = {}
        self.stats: dict[str, int] = {"ok": 0, "fail": 0, "blocked": 0}
        self._stats_lock = threading.Lock()

    @property
    def cfg(self) -> Config:
        """Настройки: нужны слою доступа, чтобы знать включённые маршруты."""
        return self._cfg

    def _count(self, key: str) -> None:
        with self._stats_lock:
            self.stats[key] += 1

    def _session(self) -> Any:
        s = getattr(self._local, "session", None)
        if s is None:
            s = curl_requests.Session(impersonate=self._cfg.http.get("impersonate", "chrome"))
            self._local.session = s
        return s

    def _next_proxy(self) -> str | None:
        if not self._cycle:
            return None
        now = time.monotonic()
        for _ in range(len(self._proxies)):
            p = next(self._cycle)
            if self._bad.get(p, 0) < now:
                return p
        return None

    def get(self, url: str, params: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None, ok=(200,)) -> Any:
        host = urlsplit(url).hostname or ""
        retries = int(self._cfg.http.get("retries", 3))
        timeout = float(self._cfg.http.get("timeout", 25))
        hdrs = {"User-Agent": UA, "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.6"}
        if headers:
            hdrs.update(headers)
        last_err = None
        # сеть на этой машине бывает без рабочего IPv6: первая попытка идёт как есть,
        # а после сбоя соединения дальше пробуем принудительно по IPv4 — иначе curl виснет на AAAA
        iface = None
        for attempt in range(retries):
            last = attempt == retries - 1
            proxy = self._next_proxy()
            self._limiter.wait(host)
            try:
                r = self._session().get(url, params=params, headers=hdrs, timeout=timeout,
                                        allow_redirects=True, proxy=proxy, interface=iface)
            except Exception as exc:  # сеть/прокси
                last_err = exc
                # в чужой сети адреса 0.0.0.0 может не быть (модем, VPN): тогда возвращаемся к обычной привязке
                iface = None if iface and "bind" in str(exc) else IFACE_V4
                if proxy:
                    self._bad[proxy] = time.monotonic() + 60 * (attempt + 1)
                self._count("fail")
                if not last:
                    time.sleep(1.5 * (attempt + 1) + random.uniform(0, 0.8))
                continue
            if r.status_code in ok:
                self._count("ok")
                self.blocked.pop(host, None)
                return r
            if r.status_code in BLOCKED_STATUS:
                self._count("blocked")
                self.blocked[host] = f"HTTP {r.status_code}: {r.text[:160]}"
                if proxy:
                    self._bad[proxy] = time.monotonic() + 120
                last_err = RuntimeError(f"{host} blocked {r.status_code}")
                if not last:
                    time.sleep(retry_after(r) or 2.0 * (attempt + 1) + random.uniform(0, 1.0))
                continue
            last_err = RuntimeError(f"{host} HTTP {r.status_code}")
            if r.status_code not in RETRY_STATUS:
                break  # 404, 400 и прочее: повтор даст тот же ответ
            if not last:
                time.sleep(0.8 * (attempt + 1))
        raise RuntimeError(f"GET {url} failed: {last_err}")

    def get_json(self, url: str, params: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None) -> Any:
        r = self.get(url, params=params, headers=headers)
        try:
            return r.json()
        except Exception as exc:
            raise RuntimeError(f"not json from {url}: {r.text[:200]}") from exc
