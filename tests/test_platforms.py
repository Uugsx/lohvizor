from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from bs4 import BeautifulSoup, Comment
from fastapi.testclient import TestClient

from lohvizor import cities, compare, i18n, match, routes, server, sources
from lohvizor.bot import parse_price, sub_sources
from lohvizor.config import Search, load
from lohvizor.db import Db
from lohvizor.engine import sell_targets
from lohvizor.fx import Fx
from lohvizor.models import Listing
from lohvizor.normalize import title_has
from lohvizor.sources import kleinanzeigen, lalafo, listam, olx, somon
from lohvizor.sources.common import day_time, price_text

from .test_bot import CHAT, press, say
from .test_server import yaml_cfg
from .test_smoke import StubFx, make_cfg

KLEIN = '''<article data-adid="34" data-href="/s-anzeige/x/34-173-1"><script type="application/ld+json">
{"title":"t","description":"gut","contentUrl":"https://img/1"}</script><span>99974 Mühlhausen</span>
<span>Heute, 17:11</span><h3>iPhone 13 256 Gb</h3><p>Verkaufe für 5 €</p><p>1.220 € VB</p></article>
<article data-adid="35" data-href="/y"><h3>iPhone 13</h3><p>Zu verschenken</p></article>'''
LISTAM = '''<a data-testid="favorite-ad-card-77" href="/ru/item/77?ld=1"><img src="//img.list.am/1.webp">
<div class="pt">Apple iPhone 13, 128 GB</div><div class="l">Кентрон</div><div class="p">119,900 ֏</div>
<div class="po111">Организация</div><div class="d">Сегодня, 20:08</div></a>'''
SOMON = '''<div><a data-marker="listing-advert_card-advert:17" href="/adv/17_x/"><meta itemprop="name" content="iPhone 13, 256 gb">
<meta itemprop="image" content="https://cdn/1"><meta itemprop="priceCurrency" content="TJS">
<meta itemprop="price" content="4 599 c."><img alt="iPhone 13, 256 gb, Душанбе"></a><span>Б/у</span></div>'''


def test_html_parsers():
    first, free = kleinanzeigen.parse(KLEIN)
    assert (first.uid, first.price, first.currency, first.city) == ("kleinanzeigen:34", 1220, "EUR", "99974 Mühlhausen")
    assert first.url == "https://www.kleinanzeigen.de/s-anzeige/x/34-173-1"
    assert first.published_at.endswith("17:11:00+01:00")
    assert free.price is None
    item = listam.parse(LISTAM)[0]
    assert (item.uid, item.price, item.currency, item.is_business) == ("listam:77", 119900, "AMD", True)
    assert (item.url, item.images) == ("https://www.list.am/ru/item/77", ["https://img.list.am/1.webp"])
    item = somon.parse(SOMON)[0]
    assert (item.uid, item.price, item.currency, item.city, item.condition) == ("somon:17", 4599, "TJS", "Душанбе", "used")
    assert kleinanzeigen.parse("") == listam.parse("") == somon.parse("") == lalafo.parse({}) == []


def test_lalafo_and_olx_countries():
    item = lalafo.parse({"items": [{"id": 5, "title": "iPhone\n13", "price": 25000, "currency": "KGS", "city": "Ош",
                                    "url": "/osh/ads/x-id-5", "created_time": 1797954701, "user_id": 9,
                                    "user": {"pro": True, "username": "u"}}, {"id": 6}]})[0]
    assert (item.title, item.price, item.url, item.is_business) == ("iPhone 13", 25000, "https://lalafo.kg/osh/ads/x-id-5", True)
    seen = []

    def get_json(url, params, headers):
        seen.append((url, params))
        return {"data": [{"id": 1, "url": "u", "title": "iPhone", "params": [
            {"key": "price", "value": {"value": 150000, "currency": "KZT", "converted_value": None}}]}]}
    search = sources.simple_search("olx_kz", "iphone", 1, price_min=100)
    got = list(sources.fetch("olx_kz", SimpleNamespace(get_json=get_json), search))[0]
    assert (got.uid, got.price, got.currency) == ("olx_kz:1", 150000, "KZT")
    assert seen[0][0] == "https://www.olx.kz/api/v1/offers/"
    assert seen[0][1]["filter_float_price:from"] == 100
    assert set(olx.SITES) <= set(sources.REGISTRY)


def test_common_parsing():
    assert price_text("1.200,50 €", "EUR") == (1200, "EUR")
    assert price_text("$1,200", "AMD") == (1200, "USD")
    assert price_text("договорная", "AMD") == (None, "AMD")
    now = datetime(2026, 12, 22, 21, 0, tzinfo=UTC)  # в Ереване уже 23-е
    assert day_time("Вчера, 20:08", "Сегодня", "Вчера", 4, now) == "2026-12-22T20:08:00+04:00"
    assert day_time("21.12.2026", "Heute", "Gestern", 1, now) == "2026-12-21T00:00:00+01:00"
    assert day_time("давно", "Heute", "Gestern", 1, now) == ""
    assert kleinanzeigen.url_for(sources.simple_search("kleinanzeigen", "iPhone 13", 5, 100)) \
        == "https://www.kleinanzeigen.de/s-sortierung:neueste/preis:100:/iphone-13/k0"


ROUTE = {"name": "Карго", "from": "UZ", "to": "RU", "currency": "RUB", "fixed": 100, "per_kg": 1000,
         "percent": 0.1, "days": 7, "duty_limit": 5000, "duty_currency": "RUB", "duty_rate": 0.5}


def test_route_cost_and_choice():
    fx = StubFx()
    assert routes.cost(ROUTE, 10000, fx, 2) == (3100, 2500)
    assert routes.cost({**ROUTE, "min": 9000}, 10000, fx) == (9000, 2500)
    args = (10000, "RUB", 30000, "RUB", "olx", "avito", fx, {"shipping_rub": 1})
    deal = routes.best(*args, [ROUTE, {**ROUTE, "name": "Дешевле", "per_kg": 0}, {**ROUTE, "name": "Выкл", "fixed": 0,
                                                                                 "per_kg": 0, "enabled": False}], 1)
    assert (deal.route, deal.days, deal.shipping_rub, deal.profit_rub) == ("Дешевле", 7, 1100, 16400)
    assert routes.best(*args, [{**ROUTE, "to": "KZ"}]).route == ""
    # без курса маршрут не считается бесплатным
    assert routes.best(*args, [{**ROUTE, "currency": "XXX"}]).route == ""


def test_duty_without_route_only_for_known_countries():
    econ = {"duty": {"rf": {"rate": 0.5}, "uz": {"rate": 0.3}}}
    duty = {sell: routes.best(1000, "RUB", 5000, "RUB", "olx_kz", sell, StubFx(), econ).duty_rub
            for sell in ("avito", "olx", "olx_pl")}
    assert duty == {"avito": 0, "olx": 300, "olx_pl": 0}  # Казахстан и Россия в ЕАЭС: пошлины нет


def test_sell_targets_follow_routes(tmp_path):
    cfg = make_cfg(tmp_path)
    assert sell_targets(cfg, "olx") == ["avito"]
    assert sell_targets(cfg, "olx_kz") == []
    cfg.routes = [{**ROUTE, "from": "*", "to": "DE"}, {**ROUTE, "from": "*", "to": "*"}]
    assert sell_targets(cfg, "olx_kz") == ["kleinanzeigen"]


def test_directions():
    assert Search(name="t", query="q").directions() == ["olx2avito", "avito2olx"]
    assert sources.parse_direction("olx_kz2avito") == ("olx_kz", "avito")
    for bad in ("olx2olx", "x2avito", "olx"):
        with pytest.raises(ValueError, match="направление"):
            sources.parse_direction(bad)


def test_fx_other_currencies(tmp_path):
    calls = []

    def get_json(url):
        calls.append(1)
        return [{"Ccy": c, "Nominal": n, "Rate": r} for c, n, r in
                (("USD", 1, 12000), ("RUB", 1, 150), ("EUR", 1, 13500), ("KZT", 1, 25), ("AMD", 10, 310))]
    fx = Fx(Db(tmp_path / "d"), SimpleNamespace(get_json=get_json), {})
    assert fx.to_rub(6, "KZT") == 1
    assert fx.to_rub(150, "AMD") == 31
    assert fx.to_rub(1, "EUR") == 90
    before = len(calls)
    assert [fx.to_rub(1, "GBP") for _ in range(5)] == [None] * 5
    assert len(calls) == before + 1


def lots(key, prices, title="iPhone 13 128GB"):
    return [Listing(source=key, ext_id=str(i), title=title, url=f"https://{key}/{i}", price=p, currency="RUB")
            for i, p in enumerate(prices)]


def test_compare(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    db = Db(cfg.db)
    feed = {"olx": [*lots("olx", [10000, 11000, 12000, 500]),
                    *lots("olx", [1], "Чехол iPhone 13 128GB"), *lots("olx", [90000], "iPhone 13 Pro 128GB")],
            "avito": lots("avito", [30000, 31000, 32000]), "somon": lots("somon", [15000])}

    def fetch(key, *a, **k):
        if key == "listam":
            raise RuntimeError("HTTP 503")
        return iter(feed[key])
    monkeypatch.setattr(sources, "fetch", fetch)
    res = compare.run(cfg, db, StubFx(), None, None, "iphone 13 128", ["olx", "avito", "somon", "listam"])
    olx_row, _, somon_row, listam_row = res["markets"]
    assert (olx_row["count"], olx_row["min_rub"], olx_row["median_rub"]) == (3, 10000, 11000)
    assert somon_row["count"] == 1
    assert "503" in listam_row["error"]
    assert (res["links"][0]["buy"], res["links"][0]["sell"]) == ("olx", "avito")
    assert all("somon" not in (x["buy"], x["sell"]) for x in res["links"])  # одно объявление не рынок


def test_price_history(tmp_path):
    db = Db(tmp_path / "d")
    for price in (1000, 1005, 900):
        db.upsert_listing(lots("olx", [price])[0].to_row(), "x", price)
    assert [h["price"] for h in db.price_history("olx:0")] == [1000, 900]


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def test_api_sources_routes_compare(web, monkeypatch):
    app, client = web
    assert len(client.get("/api/sources").json()) == len(sources.REGISTRY)
    shops = {s["key"] for s in client.get("/api/sources").json() if s["shop"]}
    assert shops == {"ozon", "wildberries", "dns", "mvideo", "vinted", "ebay"}  # магазины помечены: страница даёт их отдельно
    assert client.post("/api/settings", json={"routes": [ROUTE], "sources": ["olx_kz", "avito"]}).status_code == 200
    saved = load(app.cfg_path)
    assert (saved.routes[0]["from"], saved.routes[0]["per_kg"], saved.sources) == ("UZ", 1000, ["olx_kz", "avito"])
    assert saved.econ["shipping_rub"] == 1800
    for bad in ({"routes": [{**ROUTE, "from": "МАРС"}]}, {"routes": [{**ROUTE, "fixed": -1}]}, {"sources": ["zzz"]}):
        assert client.post("/api/settings", json=bad).status_code == 422
    app.fx = StubFx()
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(lots(key, [1000, 2000, 3000])))
    jid = client.post("/api/compare", json={"query": "iphone 13", "sources": ["olx", "avito"]}).json()["job"]
    for _ in range(100):
        job = client.get(f"/api/job/{jid}").json()
        if job["state"] != "running":
            break
        time.sleep(0.03)
    assert job["state"] == "done", job["error"]
    assert job["result"]["links"][0]["deal"]["route"] in ("Карго", "")
    assert client.get("/api/analysis?direction=olx_kz2somon").status_code == 200
    assert client.get("/api/analysis?direction=olx2zzz").status_code == 422
    assert len(client.get("/api/listings?source=olx").json()) == 3


def test_bot_sources_and_compare(bot, monkeypatch):
    bot.cfg.sources = ["olx", "avito"]
    say(bot, "/new iphone 13")
    press(bot, "s:1:src.olx_kz")
    press(bot, "s:1:src.avito")
    assert sub_sources(bot.sub(CHAT, "1")) == ["olx", "olx_kz"]
    press(bot, "s:1:src.olx")
    press(bot, "s:1:src.olx_kz")  # последнюю снять нельзя
    assert sub_sources(bot.sub(CHAT, "1")) == ["olx_kz"]
    assert sub_sources({"source": "both"}) == ["olx", "avito"]
    press(bot, "s:1:price")
    say(bot, "до 200000")
    assert bot.sub(CHAT, "1")["price_cur"] == "KZT"
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(
        lots(key, [10000, 11000, 12000] if key == "olx" else [30000, 31000, 32000])))
    bot.tg.calls.clear()
    bot.compare(CHAT, "iphone 13")
    text = bot.tg.calls[0][1]["text"]
    assert "OLX.uz: 11 000 ₽" in text
    assert "OLX.uz → Avito" in text


@pytest.mark.parametrize(("text", "cur"), [("до 5000 сом", "KGS"), ("до 5000 сомони", "TJS"), ("до 5000 сум", "UZS"),
                                           ("100-200 €", "EUR"), ("до 90 тыс тенге", "KZT"), ("до 900 zł", "PLN")])
def test_price_currencies(text, cur):
    assert parse_price(text)[2] == cur


def test_home_watch_and_shutdown(web, monkeypatch):
    app, client = web
    body = {"query": "iphone 13", "sources": ["olx", "somon"]}
    monkeypatch.setenv("TG_TOKEN", "")
    assert client.post("/api/watch", json=body).status_code == 409
    monkeypatch.setenv("TG_TOKEN", "1:x")
    monkeypatch.setenv("TG_CHAT", "42")
    first = client.post("/api/watch", json=body).json()
    assert client.post("/api/watch", json=body).json() == {"id": first["id"], "existed": True}
    assert client.get("/api/watch").json()[0]["sources"] == ["olx", "somon"]
    app.db.execute("INSERT INTO subs (chat_id, query) VALUES ('чужой', 'x')")
    assert client.delete(f"/api/watch/{first['id'] + 1}").status_code == 404
    assert client.delete(f"/api/watch/{first['id']}").status_code == 200
    assert client.post("/api/settings", json={"home": "UZ"}).status_code == 200
    assert client.post("/api/settings", json={"home": "XX"}).status_code == 422
    assert client.post("/api/settings", json={"cur": "RUB"}).status_code == 200
    assert client.get("/api/state").json()["cur"] == "RUB"
    assert client.post("/api/settings", json={"cur": "XXX"}).status_code == 422
    assert client.post("/api/settings", json={"cur": ""}).status_code == 200
    assert client.get("/api/state").json()["cur"] == ""
    app.fx = StubFx()
    state = client.get("/api/state").json()
    assert (state["home"], state["bot"]["ready"]) == ("UZ", True)
    assert state["rub_per"]["UZS"] == pytest.approx(1 / 155)
    stopped = []
    app.stop = lambda: stopped.append(1)
    assert client.post("/api/shutdown").status_code == 403
    assert client.post("/api/shutdown", headers={"X-Lohvizor": "1"}).status_code == 200
    assert stopped == [1]


def test_deal_price_from_web(web):
    app, client = web
    app.db.upsert_listing(lots("olx", [1000])[0].to_row(), "x", 1000)
    for status, price in (("work", None), ("bought", 900), ("sold", 1500)):
        assert client.post("/api/listing/olx%3A0/status", json={"status": status, "price_rub": price}).status_code == 200
    row = client.get("/api/deals").json()[0]
    assert (row["status"], row["buy_rub"], row["sell_rub"]) == ("sold", 900, 1500)


def test_compare_ignores_games_for_console(tmp_path, monkeypatch):
    """Дешёвые игры на одной из площадок не должны давать ложную прибыль."""
    cfg = make_cfg(tmp_path)
    feed = {"listam": lots("listam", [2000, 3000, 3500, 4000], "FIFA для Playstation 5"),
            "olx": lots("olx", [2000, 3000, 2500, 44000, 45000, 46000, 47000], "Playstation 5"),
            "avito": lots("avito", [50000, 52000, 54000, 900000], "Playstation 5"),
            "olx_kz": lots("olx_kz", [48000, 49000, 50000], "Playstation 5")}
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(feed[key]))
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "playstation 5", list(feed))
    count = {m["source"]: m["count"] for m in res["markets"]}
    assert count == {"listam": 0, "olx": 4, "avito": 3, "olx_kz": 3}
    assert not any("listam" in (x["buy"], x["sell"]) for x in res["links"])
    assert not any(x["doubtful"] for x in res["links"])


def test_connect_bot_from_page(web, monkeypatch):
    app, client = web
    monkeypatch.setenv("TG_TOKEN", "")
    monkeypatch.setenv("TG_CHAT", "")
    token, started = "123456:" + "a" * 30, []

    class Tg:
        def __init__(self, token):
            pass

        def call(self, method, payload=None, timeout=20):
            return {"ok": True, "result": {"username": "my_bot"}}
    monkeypatch.setattr(server, "Telegram", Tg)
    monkeypatch.setattr(server.setup_mod, "wait_chat", lambda tg, code: "42")
    monkeypatch.setattr(server, "run_bot", lambda *a: started.append(1))
    assert client.post("/api/bot/connect", json={"token": "мусор"}).status_code == 422
    assert client.post("/api/bot/connect", json={"token": token}).json()["url"].startswith("https://t.me/my_bot?start=")
    for _ in range(100):
        if started:
            break
        time.sleep(0.02)
    assert client.get("/api/bot/connect").json() == {"state": "done"}
    assert app.cfg.tg() == (token, "42")
    assert token in (app.cfg_path.parent / ".env").read_text(encoding="utf-8")
    assert client.post("/api/bot/connect", json={"token": token}).status_code == 409


def test_autostart_from_page_does_not_touch_running_copy(web, monkeypatch, tmp_path):
    _, client = web
    target, commands = tmp_path / "auto" / "file", []
    monkeypatch.setattr(server.setup_mod, "autostart_file", lambda: target)
    monkeypatch.setattr(server.setup_mod, "_run", lambda *a, **k: commands.append(a) or True)
    assert client.get("/api/autostart").json() == {"on": False}
    assert client.post("/api/autostart", json={"on": True}).json() == {"on": True}
    assert client.get("/api/autostart").json() == {"on": True}
    client.post("/api/autostart", json={"on": False})
    assert not target.exists()
    flat = [word for command in commands for word in command]
    assert not {"--now", "bootout", "bootstrap", "wscript.exe"} & set(flat)


# ---------- весь мир ----------
def next_page(data):
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


SCHEMA = {"@type": "ItemList", "itemListElement": [{"item": {
    "@type": "Product", "name": "iPhone 13", "url": "https://www.finn.no/item/77", "image": "https://x/1.jpg",
    "offers": {"price": "2500", "priceCurrency": "NOK", "itemCondition": "https://schema.org/UsedCondition"}}}]}
WORLD = {
    "finn": (f'<script type="application/ld+json">{json.dumps(SCHEMA)}</script>', "77", 2500, "NOK"),
    "craigslist_newyork": ('<li class="cl-static-search-result" title="iPhone 13"><a href="https://www.craigslist.org/view/d/x/AbC">'
                           '<div class="price">$1,350</div><div class="location">Queens</div></a></li>', "AbC", 1350, "USD"),
    "kijiji": (next_page({"props": {"pageProps": {"__APOLLO_STATE__": {"StandardListing:5": {
        "id": "5", "title": "iPhone 13", "url": "https://www.kijiji.ca/v/5", "price": {"amount": 20050}}}}}}), "5", 200.5, "CAD"),
    "marktplaats": (json.dumps({"topBlock": [{"itemId": "ad"}], "listings": [{
        "itemId": "m1", "title": "iPhone 13", "vipUrl": "/v/m1", "priceInfo": {"priceType": "FIXED", "priceCents": 10000}}]}),
        "m1", 100, "EUR"),
    # vinted_uk и njuskalo приходят от читалки markdown: подпись карточки и строка «ссылка, цена»
    "vinted_uk": ("![Image 1: iPhone 13, brand: Apple, condition: Good, 1,250.00 £, 1,300.00 £]"
                  "(https://images1.vinted.net/t/1.webp)\n\n"
                  "[](https://www.vinted.co.uk/items/9-iphone-13?referrer=catalog)\n" + " " * 4000,
                  "9", 1250, "GBP"),
    "njuskalo": ("*   ### [iPhone 13](https://www.njuskalo.hr/x/iphone-oglas-8)\n\n"
                 "[![Image 2](https://www.njuskalo.hr/i.jpg)](https://www.njuskalo.hr/x/iphone-oglas-8)1.300 €\n\n"
                 "15.12.2026.Zagreb\n\nStanje rabljeno\n" + " " * 4000, "8", 1300, "EUR"),
    "chotot": (json.dumps({"ads": [{"list_id": 3, "subject": "iPhone 13", "price": 4500000, "list_time": 1797957668000}]}),
               "3", 4500000, "VND"),
}


@pytest.mark.parametrize("key", WORLD)
def test_world_sites(key):
    page, ext_id, price, currency = WORLD[key]
    site = sources.world.SITES[key]
    [item] = sources.world.parse(page, site)
    assert (item.ext_id, item.price, item.currency) == (ext_id, price, currency)
    assert item.title.startswith("iPhone 13")
    assert re.fullmatch(r"https://[^?]+", item.url)


def test_world_urls_and_price_filter():
    asked = []

    class Net:
        def get(self, url, **kw):
            asked.append(url)
            return type("R", (), {"text": WORLD["finn"][0]})
    for key, site in sources.world.SITES.items():
        search = sources.simple_search(key, "iphone 13 & co", 10, price_max=100)
        if site.rows is sources.world.schema:
            assert list(sources.world.fetch(Net(), search, site)) == []  # 2500 дороже предела
        assert "{" not in site.url.format(q="", path="", under="", more="")
    assert all(" " not in u and "& co" not in u for u in asked)


def test_source_keys_fit_directions_and_buttons():
    for key in sources.REGISTRY:
        assert "2" not in key
        assert ":" not in key
        assert len(key) < 40


def test_glued_titles():
    assert title_has("アイフォン iPhone13 128GB", "iphone 13")
    assert match.variant("iPhone 13mini") == match.variant("iPhone 13 mini") != match.variant("iPhone 13")


def test_country_choice_sets_default_sites_but_keeps_own(web):
    app, client = web
    client.post("/api/settings", json={"sources": ["olx", "avito"]})
    client.post("/api/settings", json={"home": "CA", "lang": "en"})
    assert (app.cfg.sources, app.cfg.lang) == (["kijiji"], "en")
    client.post("/api/settings", json={"sources": ["finn"]})
    client.post("/api/settings", json={"home": "SE"})
    assert app.cfg.sources == ["finn"]
    assert client.post("/api/settings", json={"lang": "xx"}).status_code == 422


def test_page_text_has_english():
    """Новая русская строка в разметке без перевода сразу видна."""
    page = BeautifulSoup((server.WEB / "index.html").read_text(encoding="utf-8"), "lxml")
    texts = [str(n) for n in page.find_all(string=True) if n.parent.name not in ("script", "style") and not isinstance(n, Comment)]
    texts += [n[a] for n in page.find_all(True) for a in ("placeholder", "title", "aria-label") if n.get(a)]
    assert not [t for t in texts if re.search("[а-яё]", i18n.english(" ".join(t.split())), re.I)]


# ---------- город ----------
def place(source, city, region="", n=1):
    return Listing(source=source, ext_id=f"{city}{n}", title="iPhone 13 128GB", url="https://x/1", price=500 + n,
                   currency="RUB", city=city, region=region)


@pytest.mark.parametrize(("city", "item", "ok"), [
    ("Берлин", place("kleinanzeigen", "10115 Berlin"), True),
    ("berlin", place("kleinanzeigen", "80331 München"), False),
    ("munchen, berlin", place("kleinanzeigen", "80331 München"), True),
    ("New York", place("craigslist_newyork", "Queens", "New York"), True),
    ("berlin", place("finn", ""), True),
    ("Tashkent", place("olx", "Ташкент"), True),
])
def test_city_fits(city, item, ok):
    assert cities.fits(city, item) is ok


def test_compare_and_watch_by_city(web, monkeypatch):
    app, client = web
    asked = []

    def fake(key, fetcher, search, **kw):
        asked.append((key, search.limit, search.olx.city_id))
        names = ["Berlin", "Hamburg"] if key == "kleinanzeigen" else [""]
        return [place(key, c, n=n) for c in names for n in range(4)]
    monkeypatch.setattr(sources, "fetch", fake)
    data = compare.run(app.cfg, app.db, app.fx, None, None, "iphone 13", ["kleinanzeigen", "finn", "olx"], city="Tashkent")
    assert ("olx", compare.DEEP_LIMIT, 4) in asked
    assert [m["city"] for m in data["markets"]] == [False, False, True]
    data = compare.run(app.cfg, app.db, app.fx, None, None, "iphone 13", ["kleinanzeigen", "finn"], city="Berlin")
    assert ("kleinanzeigen", compare.DEEP_LIMIT, None) in asked
    assert {x["city"] for x in data["markets"][0]["items"]} == {"Berlin"}
    assert [m["city"] for m in data["markets"]] == [True, False]
    assert set(data["cities"]) == {"Berlin", "Hamburg"}
    case = compare.run(app.cfg, app.db, app.fx, None, None, "iphone 14", ["kleinanzeigen"], city="Berlin")
    assert case["cities"] == []  # чужой товар город не подсказывает
    assert "Berlin" in client.get("/api/cities?sources=kleinanzeigen").json()
    assert "Ташкент" in client.get("/api/cities?sources=olx,zzz").json()
    assert client.get("/api/cities").json() == []


def test_watch_keeps_city(web, monkeypatch):
    app, client = web
    monkeypatch.setattr(type(app.cfg), "tg", lambda self: ("t", "42"))
    body = {"query": "iphone 13", "sources": ["olx"], "city": "Ташкент"}
    assert not client.post("/api/watch", json=body).json()["existed"]
    assert client.post("/api/watch", json=body).json()["existed"]
    assert not client.post("/api/watch", json={**body, "city": ""}).json()["existed"]
    assert {w["city"] for w in client.get("/api/watch").json()} == {"", "Ташкент"}


def test_kleinanzeigen_searches_city_itself():
    class Net:
        def __init__(self, known):
            self.known, self.asked = known, []

        def get(self, url, params=None, headers=None):
            self.asked.append(url)
            return SimpleNamespace(text=KLEIN, url=f"{url}/k0l3331" if self.known and params else f"{url}/k0")
    search = sources.simple_search("kleinanzeigen", "iphone 13", 10, city=cities.latin("Берлин"))
    assert search.city == "berlin"
    item, *_ = kleinanzeigen.fetch(Net(True), search)
    assert cities.fits("Берлин", item)
    net = Net(False)
    item, *_ = kleinanzeigen.fetch(net, search)
    assert not cities.fits("Берлин", item)
    assert len(net.asked) == 2


def test_watch_takes_page_filters(web, monkeypatch):
    """Цена, состояние и продавец из фильтров страницы доходят до подписки бота."""
    app, client = web
    monkeypatch.setattr(type(app.cfg), "tg", lambda self: ("t", "42"))
    body = {"query": "iphone 13", "sources": ["olx"], "price_max": 5_000_000, "price_cur": "UZS", "condition": "used"}
    first = client.post("/api/watch", json=body).json()
    client.post("/api/watch", json={**body, "private_only": True})
    w = client.get("/api/watch").json()
    assert [x["id"] for x in w] == [first["id"]]
    assert (w[0]["price_max"], w[0]["price_cur"], w[0]["condition"], w[0]["private_only"]) == (5_000_000, "UZS", "used", True)
    assert client.post("/api/watch", json={**body, "condition": "broken"}).status_code == 422
    assert client.post("/api/watch", json={**body, "price_cur": "uzs"}).status_code == 422


def test_shop_without_key_is_marked(web, monkeypatch):
    """eBay работает и без ключа (открытая выдача), поэтому «нужен ключ» ему не пишется."""
    _app, client = web
    monkeypatch.delenv(sources.REGISTRY["ebay"].needs_key, raising=False)
    shops = {s["key"]: s for s in client.get("/api/sources").json() if s["shop"]}
    assert shops["ebay"]["keyless"] is False
    assert shops["wildberries"]["keyless"] is False
    monkeypatch.setenv(sources.REGISTRY["ebay"].needs_key, "tok")
    shops = {s["key"]: s for s in client.get("/api/sources").json() if s["shop"]}
    assert shops["ebay"]["keyless"] is False


def test_empty_shop_list_mentions_key():
    web = Path(__file__).resolve().parents[1] / "src" / "lohvizor" / "web" / "shops.js"
    js = web.read_text(encoding="utf-8")
    assert "keyless" in js and "нужен ключ" in js
