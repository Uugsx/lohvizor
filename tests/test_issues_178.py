"""Пункты 178-190 и старые хвосты: опечатки, версии, годы, цены словами, вес, кривые данные."""
from __future__ import annotations

import json

import pytest

from lohvizor import analysis, asking, auto, cities, compare, editions, flags, match
from lohvizor.bot import split_filters
from lohvizor.db import Db
from lohvizor.models import Listing
from lohvizor.normalize import condition_kind, norm_text
from lohvizor.sources import ozon


@pytest.mark.parametrize("text", [
    "ремни кожаные", "ремни gucci", "редис семена", "коньяк реми мартин", "новый афон путёвка", "samsun", "remix 2 игра ps5", "Remi Fresh кондиционер", "facebook аккаунт",
    "airports карта", "plantation книга", "редки металлы", "реджи", "Чай Узбекистан 100 г",
])
def test_178_185_real_words_stay(text):
    assert asking.tidy(text) == text


@pytest.mark.parametrize(("text", "fixed"), [
    ("ipone 13", "iphone 13"), ("iphine 13", "iphone 13"), ("айфн 13", "айфон 13"), ("samsun s23", "samsung s23"), ("афон 13", "айфон 13"), ("plastation 5", "playstation 5"),
    ("iphonex 256", "iphone x 256"), ("iphonexr", "iphone xr"), ("iphonexs max", "iphone xs max"), ("iphone 13 узбекистан", "iphone 13"),
])
def test_178_185_typos_are_fixed(text, fixed):
    assert asking.tidy(text) == fixed


def test_185_typos_in_titles():
    assert compare.relevant("Samsun S23 256", "samsung s23", []) and compare.relevant("Iphon 13 128", "iphone 13", []) and norm_text("Samsun город") == "samsun город"
    assert compare.relevant("iPhoneX 256", "iphone x", [])


@pytest.mark.parametrize(("title", "digital"), [
    ("PS5 Slim без дисков", False), ("PlayStation 5 Slim, без дисков, 2 джойстика", False), ("PS5 без диска игры", False), ("PS5 без дисковода", True), ("PS5 Slim Digital", True), ("PS5 Slim diskless", True),
])
def test_179_without_discs_is_not_digital(title, digital):
    assert ("digital" in editions.marks(title)) == digital


def test_180_mileage_area_and_percent():
    for title in ("Chevrolet Cobalt 2020 пробег 64 тыс", "Chevrolet Cobalt 2020 пробег 128", "Квартира 64 м2", "2-комнатная квартира 128 м²", "Ноутбук батарея 64%"):
        assert editions.memory(title) == "", title
    assert editions.memory("iPhone 13 128") == "128g" and editions.memory("Samsung S23 256GB") == "256g"
    assert "15in" not in editions.marks("MacBook Air M1 батарея 15%") and "15in" in editions.marks("MacBook Air 15 M2")


@pytest.mark.parametrize(("query", "years"), [
    ("cobalt не новее 2020", ("cobalt", 0, 2020)), ("cobalt до 2020", ("cobalt", 0, 2020)), ("до 2020 cobalt", ("cobalt", 0, 2020)), ("cobalt новее 2018", ("cobalt", 2018, 0)),
    ("не старше 2018 cobalt", ("cobalt", 2018, 0)), ("cobalt до 2020 года", ("cobalt", 0, 2020)), ("cobalt 2018-2020", ("cobalt", 2018, 2020)), ("cobalt с 2018 по 2020", ("cobalt", 2018, 2020)),
    ("наушники до 2020", ("наушники до 2020", 0, 0)),
])
def test_183_years(query, years):
    assert compare.split_years(query) == years


def test_182_188_stubs_and_crooked_prices(tmp_path):
    from .test_smoke import StubFx
    db = Db(tmp_path / "a.sqlite3")
    prices = [5_000_000 + n * 1000 for n in range(8)] + [1, 3_000_000, -1, 1e30, float("nan"), float("inf")]
    for n, price in enumerate(prices):
        item = Listing("olx", str(n), "iPhone 13 128GB", f"https://x/{n}", price, "UZS")
        db.upsert_listing(item.to_row(), norm_text(item.title), StubFx().to_rub(item.price, item.currency))
    assert [Listing("olx", "1", "x", "u", p).price for p in (-1, 1e30, float("nan"), 5)] == [None, None, None, 5]
    found = analysis.cheap_local(db, StubFx(), None, None)["items"]
    assert [round(i["buy"]["price"]) for i in found] == [3_000_000]


@pytest.mark.parametrize(("title", "kg"), [
    ("Магнит на холодильник", 0.5), ("Шланг для стиральной машины", 0.5), ("Насос для велосипеда", 0.5), ("Кронштейн для телевизора", 0.5), ("Подставка для PS5", 0.5), ("Аккумулятор для ноутбука", 0.5),
    ("Насадка Dyson V15", 0.5), ("Холодильник LG", 65), ("PS5 Slim", 5), ("Ноутбук Lenovo", 3), ("Телевизор Samsung 55", 15), ("Продам велосипед", 18), ("Пылесос Dyson V15", 5),
])
def test_186_weight_of_accessories(title, kg):
    assert auto.weigh(title) == kg


@pytest.mark.parametrize("title", ["iPhone 13 not new", "iPhone 13 новые наушники в подарок", "iPhone 13 yangi batareya", "PS5 новый джойстик", "Новый джойстик + PS5", "iPhone 13 новый экран"])
def test_187_new_thing_is_not_a_new_item(title):
    assert condition_kind("", title) != "new"


def test_187_really_new():
    assert condition_kind("", "Новый iPhone 13") == "new" and condition_kind("", "Новый джойстик DualSense") == "new" and condition_kind("", "Yangi iPhone 13") == "new"


def test_189_strange_ozon_card():
    good = {"sku": 1, "action": {"link": "/product/1"}, "mainState": ["мусор", None, {"type": "textAtom", "id": "name", "textAtom": {"text": "iPhone 13"}},
                                                                         {"type": "priceV2", "priceV2": {"price": [{"text": "50 000 ₽"}]}}]}
    state = {"widgetStates": {"tileGridDesktop-1": json.dumps({"items": ["строка", 5, None, good]}), "tileGridDesktop-2": "[1]"}}
    assert len(ozon.parse(state)) <= 1


@pytest.mark.parametrize(("text", "price"), [
    ("айфон 13 до пяти миллионов", (None, 5e6)), ("iphone 13 до 4млн500", (None, 4.5e6)), ("iphone 13 до 4 млн 500 тыс", (None, 4.5e6)), ("iphone 13 до полутора миллионов", (None, 1.5e6)),
    ("iphone 13 от двух до пяти миллионов", (2e6, 5e6)), ("iphone 13 до пятисот тысяч", (None, 5e5)), ("iphone 13 до полмиллиона", (None, 5e5)),
])
def test_8_price_in_words(text, price):
    query, found, _, _ = split_filters(text, "UZS")
    assert norm_text(query) == "iphone 13" and found[:2] == price


@pytest.mark.parametrize(("text", "city"), [
    ("iphone 13 ош", "ош"), ("iphone 13 в оше", "ош"), ("iphone 13 душанбе", "душанбе"), ("iphone 13 каракалпакстан", "каракалпакстан"), ("iphone 13 худжанд", "худжанд"),
])
def test_11_31_cities(text, city):
    assert split_filters(text)[0] == "iphone 13" and split_filters(text)[3] == city and cities.known(city)


@pytest.mark.parametrize(("title", "query", "fits"), [
    ("Galaxy Watch 6 Classic 47mm", "galaxy watch 6", False), ("Galaxy Watch 6 Classic 47mm", "galaxy watch 6 classic", True), ("Galaxy Watch 6 44mm", "galaxy watch 6", True),
    ("iPhone 13 PM 256", "iphone 13 pro max", True), ("iPhone 13 PM 256", "iphone 13", False),
    ("Велосипедный шлем", "велосипед", False), ("Велосипед горный", "велосипед", True), ("Велосипедный шлем", "велосипедный шлем", True), ("Замена стекла iPhone 13", "iphone 13", False),
    ("Шнурки Nike Air Max", "nike air max", False), ("Nike Air Max", "nike air max", True), ("iPhone 13, замена экрана", "iphone 13", True), ("Замена стекла iPhone 13", "замена стекла iphone 13", True),
    ("İPHONE 13 128", "iphone 13", True), ("ıphone 13 128", "iphone 13", True),
])
def test_29_30_112_relevance(title, query, fits):
    assert compare.relevant(title, query, []) == fits


def test_112_turkish_query():
    assert match.generation(asking.tidy("İPHONE 13")) == "iphone:13"


@pytest.mark.parametrize(("text", "kind"), [
    ("Cobalt 2018\nКузов гнилой", flags.BROKEN), ("Nexia 3\nне на ходу", flags.BROKEN), ("Nexia 3 крашеная", flags.PAINTED), ("Cobalt\nкрашен капот", flags.PAINTED),
])
def test_123_car_flags(text, kind):
    assert kind in dict(flags.find(text))


@pytest.mark.parametrize("text", ["Cobalt\nне бит, не крашен", "Cobalt\nне крашеная", "Cobalt\nкузов не гнилой", "Шкаф крашеный", "Cobalt на ходу"])
def test_123_no_false_flags(text):
    assert not flags.find(text)


def test_129_trade_is_not_a_sale():
    from lohvizor import bot as bot_mod
    from lohvizor import swap

    from .test_smoke import StubFx
    from .test_swap import lot, sub
    title = "Обмен Nexia 3 на Cobalt"
    assert compare.trade_only(title, "nexia 3") and not compare.relevant(title, "cobalt", [])
    assert swap.offered(title) == "Nexia 3" and swap.offered("Nexia 3, обмен на Cobalt") == "Nexia 3, обмен на Cobalt"
    item = lot(1, title, 100_000, "Обмен на Cobalt")
    assert bot_mod.matches(sub("nexia 3", "Chevrolet Cobalt 2020"), item, StubFx()) and not bot_mod.matches(sub("nexia 3", ""), item, StubFx())


def test_181_neighbours_only_look(web):
    from fastapi.testclient import TestClient

    from lohvizor import server

    api = server.NetworkGuard(TestClient(server.create_app(str(web[0].cfg_path))).app)
    near, own = (TestClient(api, base_url="http://192.168.1.5:8765", client=(who, 1)) for who in ("192.168.1.50", "127.0.0.1"))
    assert near.get("/api/export.csv").status_code == 403 and own.get("/api/export.csv").status_code == 200
    for path in ("/api/watch", "/api/stock", "/api/hidden", "/api/shops", "/api/scan", "/api/section", "/api/sections/refresh", "/api/demand", "/api/listing/olx:1/status", "/api/update"):
        assert near.post(path, json={}).status_code == 403, path
        assert own.post(path, json={}).status_code != 403, path
    assert near.delete("/api/watch/1").status_code == 403 and near.get("/api/stock").status_code == 200
    assert near.post("/api/compare", json={"query": "", "sources": ["olx"]}).status_code == 422  # искать соседу можно


def test_184_country_by_the_clock(web, monkeypatch):
    import time as clock

    from lohvizor import zone
    _, page = web
    monkeypatch.setattr(compare, "run", lambda *a, **k: {"markets": []})

    def currency():
        jid = page.post("/api/compare", json={"query": "iphone 13 до 5 млн", "sources": ["olx", "avito"]}).json()["job"]
        for _ in range(100):
            if (job := page.get(f"/api/job/{jid}").json())["state"] != "running":
                return job["result"]["price"]["cur"]
            clock.sleep(0.02)
        return None
    assert currency() == "RUB"
    monkeypatch.setattr(zone, "name", lambda: "Asia/Tashkent")
    assert currency() == "UZS"


def test_186_weight_has_a_limit(web):
    assert web[1].post("/api/compare", json={"query": "iphone 13", "sources": ["olx"], "weight": 1e300}).status_code == 422


def test_101_digest_is_sent_again_to_the_one_who_missed_it(bot, monkeypatch):
    from lohvizor import bot as bot_mod
    said, dead = [], {"2"}
    bot.chats = {"1", "2", "3"}
    monkeypatch.setattr(bot_mod.digest, "build", lambda *a: "сводка")

    def say(chat, text, *a):
        if chat == "3":
            return {"ok": False, "error_code": 403}  # этот бота заблокировал
        said.append(chat)
        return {"ok": chat not in dead}
    bot.say = say
    import time as clock
    noon = clock.mktime((2026, 12, 24, 12, 0, 0, 0, 0, -1))
    assert bot.digest_tick(noon) and said == ["1", "2"]
    assert not bot.digest_tick(noon) and said == ["1", "2", "2"]
    dead.clear()
    assert bot.digest_tick(noon) and said == ["1", "2", "2", "2"]
    assert not bot.digest_tick(noon) and len(said) == 4  # дошло: больше не шлём


def test_63_local_build_number():
    from lohvizor import updates
    assert updates.number("1.7.1+local") == (1, 7, 1) and updates.number("1.7.1-rc") == ()


def test_69_huge_shot_is_refused():
    import base64

    from lohvizor import report
    with pytest.raises(ValueError, match="Снимок"):
        report.picture(base64.b64encode(b"\xff\xd8\xff" + b"0" * report.MAX_SHOT).decode())


def test_94_update_that_did_not_close(tmp_path):
    import subprocess
    import sys

    from lohvizor import upgrade
    assert not upgrade.stuck(tmp_path)
    (tmp_path / "update").mkdir()
    note = tmp_path / "update" / upgrade.STUCK
    for text in (upgrade.MAC, upgrade.LINUX, upgrade.WINDOWS):
        assert "$note" in text or "LV_NOTE" in text
    if sys.platform != "win32":  # «программа» так и не закрылась: ждём ноль секунд вместо ста двадцати
        import os
        script = upgrade.LINUX.replace("120", "0")
        assert subprocess.run(["/bin/sh", "-c", script, "x", str(tmp_path / "app"), str(tmp_path / "new"), str(tmp_path / "old"), str(os.getpid()), str(note)], check=False).returncode == 1
        assert upgrade.stuck(tmp_path)
        shell = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"  # на Ubuntu sh это dash: он строже
        for nowhere in ("", str(tmp_path / "нет" / "x")):  # отметку некуда писать: сценарий всё равно доходит до конца
            assert subprocess.run([shell, "-c", script, "x", str(tmp_path / "app"), str(tmp_path / "new"), str(tmp_path / "old"), str(os.getpid()), nowhere], check=False).returncode == 1


def test_116_reading_works_in_a_closed_folder(tmp_path, monkeypatch):
    import os
    import sys

    from lohvizor import cli
    if sys.platform == "win32" or not os.getuid():
        pytest.skip("права на папку там устроены иначе")
    path = tmp_path / "config.yaml"
    path.write_text("db: data/a.sqlite3\n", encoding="utf-8")
    folder = tmp_path / "data"
    Db(folder / "a.sqlite3").close()
    folder.chmod(0o555)
    try:
        assert cli.main([str(path), "report"]) == 0
    finally:
        folder.chmod(0o755)


# 113: пороги, которые раньше можно было сдвинуть, и ни один тест не заметил бы
def test_113_edges():
    from lohvizor import bot as bot_mod
    from lohvizor import flip
    assert (bot_mod.MAX_TEXT, editions.ENOUGH, flip.STUB, flip.DOUBT, flip.MIN_LIKE) == (4000, 3, 0.02, 0.65, 5)
    assert asking._fix("iphne") == "iphone" and asking._fix("iphhe") == "iphhe"  # одна правка, не две
    line = "я" * 999 + "\n"
    assert max(map(len, bot_mod.split_text(line * 9))) <= 4000 and "".join(bot_mod.split_text(line * 9)).count("я") == 999 * 9
    assert max(map(len, bot_mod.split_text("я" * 8001))) == 4000
    assert len(bot_mod.split_text("я" * 2000 + "\n" + "ю" * 1999)) == 1 and len(bot_mod.split_text("я" * 2000 + "\n" + "ю" * 2000)) == 2
    row = {"images": json.dumps([f"https://x/{n}" for n in range(9)])}
    assert len(analysis._images(row)) == 4
    spread = [100.0, 100.0, 100.0, 100.0, 200.0, 200.0, 200.0, 200.0]
    assert flip.trust(50, True, spread, False, False)[1] == ["spread"] and compare.quartile(spread) == 200 - 100
    goods_ = [(Listing("olx", str(n), "iPhone 13", "u", 100.0, "RUB", condition="used"), 100.0) for n in range(5)]
    shop = [(Listing("olx", "9", "iPhone 13", "u", 900.0, "RUB", is_business=True), 900.0)]
    assert flip.market_prices(goods_ + shop) == [100.0] * 5 and flip.market_prices(goods_[:4] + shop) == [100.0] * 4 + [900.0]
    for price, stub in ((649.0, False), (19.0, True), (21.0, False)):
        assert flip.stub(Listing("olx", "1", "x", "u", price), price, 1000.0, flip.STUB) == stub


# 93: ветки, до которых тесты раньше не доходили
def pages(source, per_page, make, monkeypatch=None):
    """Площадка из двух страниц: (сколько страниц спросили, что отдала)."""
    from types import SimpleNamespace
    asked = []

    def get(url, **kw):
        asked.append(url)
        start = (len(asked) - 1) * per_page
        return SimpleNamespace(text=make(range(start, start + per_page)), json=lambda: None)
    return asked, SimpleNamespace(get=get, get_json=lambda url, **kw: json.loads(get(url).text))


def test_93_ebay_api(monkeypatch):
    from lohvizor.sources import ebay, simple_search
    monkeypatch.setenv(ebay.TOKEN_ENV, "test")

    def make(numbers):
        cards = [{"itemId": f"v1|{n}", "itemWebUrl": f"https://www.ebay.com/itm/{n}", "title": f"iPhone 13 {n}", "price": {"value": "300.5", "currency": "usd"}, "condition": "Used",
                  "image": {"imageUrl": "https://x/1.jpg"}, "additionalImages": [{"imageUrl": "https://x/2.jpg"}, None], "seller": {"username": "bob", "sellerAccountType": "BUSINESS"},
                  "itemLocation": {"country": "US"}} for n in numbers]
        return json.dumps({"itemSummaries": ["мусор", {"title": "без ссылки"}, *cards]})
    asked, fetcher = pages("ebay", 50, make)
    found = list(ebay.fetch(fetcher, simple_search("ebay", "iphone 13", 70)))
    first = found[0]
    assert len(found) == 70 and len(asked) == 2 and "offset=50" in asked[1]
    assert (first.price, first.currency, first.condition, first.seller, first.is_business, first.region, len(first.images)) == (300.5, "USD", "Used", "bob", True, "US", 2)
    asked.clear()
    seen = simple_search("ebay", "iphone 13", 200)
    seen.known, seen.stop_after = lambda item: True, 5
    assert len(list(ebay.fetch(fetcher, seen))) == 50 and len(asked) == 1  # всё знакомо: следующую страницу не берём
    assert ebay._num({"value": "дорого"}) is None and ebay._num("5") is None


@pytest.mark.parametrize("name", ["vinted", "mvideo"])
def test_93_reader_sites_page_by_page(name, monkeypatch):
    from types import SimpleNamespace

    from lohvizor.sources import mvideo, simple_search, vinted
    site = {"vinted": vinted, "mvideo": mvideo}[name]
    asked = []

    def page(*a, **k):
        asked.append(1)
        return SimpleNamespace(text="страница"), ""
    monkeypatch.setattr(vinted.access, "ask", lambda *a, **k: ("страница", asked.append(1)))
    fetcher = SimpleNamespace(get=lambda *a, **k: page()[0])
    monkeypatch.setattr(site, "parse", lambda text, **k: [Listing(name, f"{len(asked)}-{n}", "iPhone 13", "u", 100.0) for n in range(24)])
    search = simple_search(name, "iphone 13", 30)
    assert len(list(site.fetch(fetcher, search))) == 30 and len(asked) == 2
    asked.clear()
    search.limit, search.known, search.stop_after = 90, lambda item: True, 3
    assert len(list(site.fetch(fetcher, search))) == 24 and len(asked) == 1
    monkeypatch.setattr(site, "parse", lambda text, **k: [])
    fetcher.get = lambda *a, **k: SimpleNamespace(text="Ничего не найдено")
    assert list(site.fetch(fetcher, search)) == []

    def fail(*a, **k):
        raise RuntimeError("закрыто")
    monkeypatch.setattr(vinted.access, "ask", fail)
    fetcher.get = fail
    with pytest.raises(RuntimeError, match=name):
        list(site.fetch(fetcher, search))


@pytest.mark.parametrize("system", ["linux", "win32", "darwin"])
def test_93_update_is_prepared(system, tmp_path, monkeypatch):
    import os

    from lohvizor import upgrade
    app, file, ran = tmp_path / "Lohvizor.AppImage", tmp_path / "new.bin", []
    app.write_text("старая", encoding="utf-8")
    monkeypatch.setattr(upgrade.sys, "platform", system)
    monkeypatch.setattr(upgrade, "target", lambda: app)
    monkeypatch.setattr(upgrade, "spawn", ran.append)
    monkeypatch.setattr(upgrade, "unpack_mac", lambda *a: tmp_path / "new.app")
    monkeypatch.setattr(upgrade, "download", lambda *a: file.write_text("новая", encoding="utf-8") and file)
    for name in ("LV_EXE", "LV_SETUP", "LV_NOTE"):
        monkeypatch.setenv(name, "")
    (tmp_path / "update").mkdir()
    (tmp_path / "update" / upgrade.STUCK).touch()
    with pytest.raises(upgrade.UpgradeError):
        upgrade.prepare("https://x/a", "", "9.9.9", tmp_path, lambda text: None)
    install = upgrade.prepare("https://x/a", "0" * 64, "9.9.9", tmp_path, lambda text: None)
    assert not ran and not upgrade.stuck(tmp_path)  # старая отметка снята, а запускается всё только последним шагом
    install()
    note = str(tmp_path / "update" / upgrade.STUCK)
    assert note in ran[0] or os.environ["LV_NOTE"] == note
    monkeypatch.undo()


def test_93_what_to_replace(tmp_path, monkeypatch):
    from lohvizor import upgrade
    assert upgrade.target() is None  # из исходников обновляться нечему
    app = tmp_path / "Lohvizor.AppImage"
    app.write_text("x", encoding="utf-8")
    monkeypatch.setattr(upgrade.sys, "frozen", True, raising=False)
    monkeypatch.setattr(upgrade.sys, "platform", "linux")
    monkeypatch.setenv("APPIMAGE", str(app))
    assert upgrade.target() == app
    monkeypatch.setenv("APPIMAGE", str(tmp_path / "нет"))
    assert upgrade.target() is None
    monkeypatch.setattr(upgrade.sys, "platform", "win32")
    monkeypatch.setattr(upgrade.sys, "executable", str(app))
    assert upgrade.target() is None
    (tmp_path / "unins000.exe").touch()
    assert upgrade.target() == app


def test_163_docs_know_the_swap():
    from pathlib import Path
    docs = Path(__file__).parent.parent / "docs"
    api, bot_doc = (docs / "API.md").read_text(encoding="utf-8"), (docs / "BOT.md").read_text(encoding="utf-8")
    assert all(x in api for x in ("/api/swap`", "/api/swap/recount", "`swap` в `POST`")) and "/swap" in bot_doc


def test_115_pillow_has_an_upper_bound():
    import tomllib
    from pathlib import Path
    text = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8"))
    need = [d for group in [text["project"]["dependencies"], *text["project"].get("optional-dependencies", {}).values()] for d in group if d.lower().startswith("pillow")]
    assert need and all("<" in d for d in need)
