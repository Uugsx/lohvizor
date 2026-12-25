"""Общее для разбора HTML-площадок."""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone

SIGNS = {"€": "EUR", "$": "USD", "₽": "RUB", "֏": "AMD", "c.": "TJS"}
HTML_HEADERS = {"Accept": "text/html"}
_NUMBER = re.compile(r"\d[\d\s\u00a0.,]*")
_TIME = re.compile(r"(\d{1,2}):(\d{2})")
_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")


def price_text(text: str, currency: str) -> tuple[float | None, str]:
    """«1.200 € VB», «119,900 ֏», «4 599 c.» -> число и валюта. Цены на площадках целые."""
    m = _NUMBER.search(text or "")
    if not m:
        return None, currency
    raw = re.sub(r"[.,]\d{1,2}$", "", m.group(0).strip().rstrip(".,"))  # копейки отбрасываем
    value = float(re.sub(r"\D", "", raw) or 0)
    found = next((code for sign, code in SIGNS.items() if sign in text), currency)
    return value or None, found


def central_europe(now: datetime | None = None) -> float:
    """Часы Берлина: зимой +1, летом +2. Считаем сами: на Windows списка поясов у Python нет."""
    at = (now or datetime.now(UTC)).astimezone(UTC)

    def last_sunday(month: int) -> datetime:
        day = datetime(at.year, month, 31, 1, tzinfo=UTC)
        return day - timedelta(days=(day.weekday() + 1) % 7)
    return 2.0 if last_sunday(3) <= at < last_sunday(10) else 1.0


def day_time(text: str, today: str, yesterday: str, offset: float,
             now: datetime | None = None) -> str:
    """«Heute, 17:11», «Вчера, 20:08», «21.12.2026» -> ISO. Непонятное даёт пустую строку."""
    zone = timezone(timedelta(hours=offset))
    base = (now or datetime.now(zone)).astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    date = _DATE.search(text or "")
    if date:
        day, month, year = map(int, date.groups())
        try:
            return datetime(year, month, day, tzinfo=zone).isoformat()
        except ValueError:  # «31.02.2026» и прочие опечатки: дату не знаем, объявление не теряем
            return ""
    clock = _TIME.search(text or "")
    if not clock:
        return ""
    if yesterday in text:
        base -= timedelta(days=1)
    elif today not in text:
        return ""
    return (base + timedelta(hours=int(clock[1]), minutes=int(clock[2]))).isoformat()
