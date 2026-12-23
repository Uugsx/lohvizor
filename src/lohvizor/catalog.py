"""Дерево разделов OLX: тягается с сайта, кладётся в БД, из сети берётся редко."""
from __future__ import annotations

import json
import re
import time
from collections.abc import Iterable

from .http_client import Fetcher
from .sources.olx import Site

HOME = "https://www.olx.uz/"
HEADERS = {"Accept": "text/html", "Referer": HOME}
SLUG = re.compile(r'href="/([a-z0-9-]+)/"')
TOP = re.compile(r'href="/([a-z0-9-]+)/"[^>]*>([^<]{2,60})<')
SUB = re.compile(r'href="/([a-z0-9-]+/[a-z0-9-]+)/"[^>]*>([^<]{2,80})<')
CAT_ID = re.compile(r'\\?"category\\?":\s*\{\\?"id\\?":\s*(\d+)')
TITLE = re.compile(r"<title>([^<]{2,80})</title>")

SKIP = {"mobileapps", "landingbundles", "pravila-servisa-olxuz", "sitemap", "popular",
        "howitworks", "zhurnal", "oz", "dostavka", "bezopasnost", "pomoshch"}

CITY_WORDS = {
    "tashkent", "toshkent", "samarkand", "samarqand", "buhara", "buharskaya-oblast",
    "andizhan", "andizhanskaya-oblast", "fergana", "ferganskaya-oblast", "dzhizak",
    "dzhizakskaya-oblast", "namangan", "namanganskaya-oblast", "navoi", "navoiyskaya-oblast",
    "kashkadarya", "kashkadarskaya-oblast", "surkhandarya", "surhandarskaya-oblast",
    "sirdarya", "syrdarya", "horezm", "horezmskaya-oblast", "karakalpakstan",
    "respublika-karakalpakstan", "gulistan", "tashkentskaya-oblast", "toshkent-oblast",
    "uzbekistan", "respublika-uzbekistan",
}


def _clean(name: str) -> str:
    name = re.sub(r"<[^>]+>", "", name)
    name = re.sub(r"\s+", " ", name).strip(" -—·|,")
    return name[:60]


H1 = re.compile(r"<h1[^>]*>(.{0,120}?)</h1>", re.S)
PREFIX = re.compile(
    r"^(продажа|аренда|купить|работа|вакансия|услуги|сдам|снять|обмен)\s+", re.I)


def _name_from_title(html: str) -> str:
    m = H1.search(html) or TITLE.search(html)
    if not m:
        return ""
    name = _clean(m.group(1).split("—")[0].split("|")[0])
    name = PREFIX.sub("", name).strip()
    name = re.sub(r"\s+в\s+[А-ЯЁа-яё].*$", "", name).strip()
    if name[:1].islower():
        name = name[:1].upper() + name[1:]
    return name[:40]


STATE = re.compile(r'__PRERENDERED_STATE__\s*=\s*("(?:\\.|[^"\\])*")')


def parse_state(html: str) -> list[dict]:
    """Разделы двух верхних уровней из данных главной страницы: они там все сразу."""
    found = STATE.search(html)
    if not found:
        return []
    try:
        raw = json.loads(json.loads(found[1]))["categories"]["list"]
        cats = {c["id"]: c for c in (raw.values() if isinstance(raw, dict) else raw)}
        rows = [(c["level"], c.get("displayOrder") or 0, c, cats.get(c["parentId"])) for c in cats.values() if c["level"] in (1, 2)]
        rows.sort(key=lambda r: r[:2])
        return [{"id": int(c["id"]), "name": _clean(c["name"]), "slug": c["path"], "parent": top["path"] if top else None}
                for level, _, c, top in rows if level == 1 or top]
    except (ValueError, KeyError, TypeError, AttributeError):  # OLX поменял страницу
        return []


def read(fetcher: Fetcher, site: Site) -> list[dict]:
    """Список разделов любого OLX одним запросом."""
    home = f"https://www.olx.{site.domain}/"
    return parse_state(fetcher.get(home, headers={"Accept": "text/html", "Referer": home}).text)


def crawl(fetcher: Fetcher, pause: float = 0.6, on_step=None) -> list[dict]:
    """Плоский список разделов: {id, name, slug, parent}. Родитель — слаг верхнего раздела."""
    rows: list[dict] = []
    home = fetcher.get(HOME, headers=HEADERS).text
    ready = parse_state(home)
    if ready:
        return ready  # иначе по старинке: страница за страницей
    labels = {s: _clean(t) for s, t in TOP.findall(home)}
    tops: Iterable[str] = dict.fromkeys(SLUG.findall(home))
    for top in tops:
        if top in CITY_WORDS or top in SKIP:
            continue
        try:
            page = fetcher.get(f"{HOME}{top}/", headers=HEADERS).text
        except Exception:
            continue
        top_id = CAT_ID.search(page)
        if not top_id:
            continue
        rows.append({"id": int(top_id.group(1)),
                     "name": labels.get(top) or _name_from_title(page) or top.capitalize(),
                     "slug": top, "parent": None})
        subs = {s: _clean(t) for s, t in SUB.findall(page)}
        time.sleep(pause)
        for sub, label in subs.items():
            if not sub.startswith(top + "/") or sub.startswith("oz/"):
                continue
            if sub.split("/")[-1] in CITY_WORDS:
                continue
            try:
                sp = fetcher.get(f"{HOME}{sub}/", headers=HEADERS).text
            except Exception:
                continue
            cid = CAT_ID.search(sp)
            title_name = _name_from_title(sp)
            if not cid or not title_name:
                continue
            translit = label and label.lower() == label and " " not in label
            name = (title_name[:1].upper() + title_name[1:]) if translit else (label or title_name)
            rows.append({"id": int(cid.group(1)), "name": name, "slug": sub, "parent": top})
            if on_step:
                on_step(name)
            time.sleep(pause)
    # id верхних разделов совпадает с их страницами — уберём возможные дубли
    seen: set[int] = set()
    out = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        out.append(r)
    return out
