from __future__ import annotations

import time
from typing import Any

from .db import Db
from .http_client import Fetcher

CBU_URL = "https://cbu.uz/ru/arkhiv-kursov-valyut/json/"
RETRY_AFTER = 300.0  # сек: после сбоя CBU не дёргаем сеть на каждое объявление


class Fx:
    """Курсы CBU в UZS за единицу валюты + кросс-курс RUB<->UZS."""

    def __init__(self, db: Db, fetcher: Fetcher, cfg: dict[str, Any]):
        self._db = db
        self._fetcher = fetcher
        self._ttl = int(cfg.get("cache_ttl", 21600))
        self._fallback = float(cfg.get("fallback_rub_uzs", 155.0))
        self._fallback_usd = float(cfg.get("fallback_usd_uzs") or 12000.0)
        self._fallback_eur = float(cfg.get("fallback_eur_uzs") or self._fallback_usd * 1.05)
        self._retry_at = 0.0
        self._unknown: set[str] = set()
        self.origin = ""  # откуда последние курсы: live, cache, stale (старый кэш после сбоя) или fallback

    def _live(self) -> dict[str, float]:
        data = self._fetcher.get_json(CBU_URL)
        out: dict[str, float] = {}
        for row in data:
            ccy = str(row.get("Ccy", "")).upper()
            nominal = float(row.get("Nominal") or 1)
            rate = float(row.get("Rate") or 0)
            if ccy and rate:
                out[ccy] = rate / nominal
        return out

    def rates(self, force: bool = False) -> dict[str, float]:
        """uzs_per_* — сколько UZS за 1 единицу валюты. force — перечитать CBU мимо кэша."""
        cached = self._db.get_fx("uzs_per_usd")
        if not force and cached and time.time() - cached[1] < self._ttl:
            self.origin = "cache"
            return {"uzs_per_usd": cached[0],
                    "uzs_per_rub": (self._db.get_fx("uzs_per_rub") or (self._fallback, 0))[0],
                    "uzs_per_eur": (self._db.get_fx("uzs_per_eur") or (cached[0] * 1.05, 0))[0]}
        try:
            if not force and time.monotonic() < self._retry_at:
                raise RuntimeError("CBU: пауза после сбоя")
            live = self._live()
            usd = live.get("USD")
            rub = live.get("RUB")
            eur = live.get("EUR")
            if not usd or not rub or not eur:
                raise RuntimeError("CBU: нет USD/RUB/EUR")
            for code, value in live.items():
                self._db.set_fx(f"uzs_per_{code.lower()}", value)
            self._db.set_fx("uzs_per_usd", usd)
            self._db.set_fx("uzs_per_rub", rub)
            self._db.set_fx("uzs_per_eur", eur)
            self.origin = "live"
            return {"uzs_per_usd": usd, "uzs_per_rub": rub, "uzs_per_eur": eur}
        except Exception:
            if time.monotonic() >= self._retry_at:
                self._retry_at = time.monotonic() + RETRY_AFTER
            if cached:
                self.origin = "stale"
                return {"uzs_per_usd": cached[0],
                        "uzs_per_rub": (self._db.get_fx("uzs_per_rub") or (self._fallback, 0))[0],
                        "uzs_per_eur": (self._db.get_fx("uzs_per_eur") or (cached[0] * 1.05, 0))[0]}
            self.origin = "fallback"
            return {"uzs_per_usd": self._fallback_usd, "uzs_per_rub": self._fallback,
                    "uzs_per_eur": self._fallback_eur}

    def _other(self, cur: str) -> float | None:
        """Курс валюты вне основной тройки. Нет в кэше: один раз перечитываем CBU."""
        row = self._db.get_fx(f"uzs_per_{cur.lower()}")
        if not row and cur not in self._unknown and time.monotonic() >= self._retry_at:
            self.rates(force=True)
            row = self._db.get_fx(f"uzs_per_{cur.lower()}")
            if not row:
                self._unknown.add(cur)
        return row[0] if row else None

    def to_rub(self, price: float | None, currency: str) -> float | None:
        if not price:
            return None
        cur = (currency or "").upper()
        r = self.rates()
        if cur in ("UZS", "СУМ", "SUM"):
            return price / r["uzs_per_rub"]
        if cur in ("RUB", "RUR", "₽"):
            return price
        if cur in ("USD", "$", "UYE"):  # UYE на OLX привязан к USD 1:1
            return price * r["uzs_per_usd"] / r["uzs_per_rub"]
        if cur in ("EUR", "€"):
            return price * r["uzs_per_eur"] / r["uzs_per_rub"]
        other = self._other(cur) if cur else None
        return price * other / r["uzs_per_rub"] if other else None
