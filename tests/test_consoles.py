"""«PlayStation 5» это приставка, а не игра к ней и не подставка."""
import pytest

from lohvizor import compare, consoles, sources
from lohvizor.db import Db
from lohvizor.models import Listing

from .test_smoke import StubFx, make_cfg


@pytest.mark.parametrize("title", [
    "PS5", "Playstation 5", "Konsola Playstation 5 slim 1tb cfi 2116", "PlayStation 5 Slim 1tb napęd + 2 pady",
    "Ps5 slim dwa pady ładowarka !", "Игровая приставка PlayStation 5 1 тб", "GTA 6 + PS5 с дисководом + 2 джойстик",
    "Sony PlayStation 5 Slim 1TB Disc Edition + Vertical Stand", "Žaidimų konsolė PS5", "Xbox Series X 1TB", "Nintendo Switch OLED"])
def test_console(title):
    assert consoles.grade(title) == consoles.SURE


@pytest.mark.parametrize("title", [
    "Gra Playstation 5 Uncharted Kolekcja", "Mafia The Old Country ps5 žaidimas", "Ps5 pultelis", "PS5 pultelio stovas GTA VI",
    "Playstation 5 controller", "Stovas Ps5 slim digital", "Ładowarka na 2 pady ps5", "Nba 2K27 na PS5", "Dualsense ps5 gta 6 biały",
    "PS 5 Ohjain", "Sony ps5 portal новая", "Геймпад Sony DualSense Ps 5 Black", "Titan God Atlas Controller Stand PS5"])
def test_not_a_console(title):
    assert consoles.grade(title) == consoles.OTHER
    assert not compare.relevant(title, "PlayStation 5", [])


@pytest.mark.parametrize("title", [
    "Avatar ps5", "Elden Ring PS5", "PlayStation 5 + GTA 6", "PlayStation 5 с 2 геймпадами", "PlayStation 5 не новая в коробке"])
def test_price_decides(title):
    assert consoles.grade(title) == consoles.DOUBT


@pytest.mark.parametrize(("query", "yes"), [
    ("PlayStation 5", True), ("ps5 slim 1tb", True), ("приставка ps5", True), ("xbox series x", True), ("nintendo switch 2", True),
    ("Elden Ring PS5", False), ("геймпад ps5", False), ("iphone 16", False), ("playstation portal", False)])
def test_what_is_asked(query, yes):
    assert consoles.asked(query) is yes


def test_game_queries_untouched():
    assert compare.relevant("Elden Ring PS5", "elden ring ps5", [])
    assert compare.relevant("Геймпад DualSense PS5", "геймпад ps5", [])


def lots(*rows):
    return [Listing(source="vinted_lt", ext_id=str(n), title=t, url=f"https://x/{n}", price=p, currency="RUB")
            for n, (t, p) in enumerate(rows)]


def search(tmp_path, monkeypatch, found):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(found))
    return compare.run(cfg, Db(cfg.db), StubFx(), None, None, "playstation 5", ["vinted_lt"])["markets"][0]


GAMES = [("Avatar ps5", 1500), ("Call of Duty PS5", 1800), ("Titan God Atlas Controller Stand PS5", 2700), ("Gra PS5", 1900), ("Reanimal PS5", 2500)]


def test_only_games(tmp_path, monkeypatch):
    row = search(tmp_path, monkeypatch, lots(*GAMES))
    assert row["count"] == 0
    assert row["others"] == 5


def test_consoles_among_games(tmp_path, monkeypatch):
    row = search(tmp_path, monkeypatch, lots(*GAMES, ("PS5 Slim 1TB", 62000), ("Playstation 5", 65000), ("PS5 ghost of yotei", 70000)))
    assert row["count"] == 3
    assert row["min_rub"] == 62000


@pytest.mark.parametrize("title", [
    "Play Station 5 Slim 1тб", "Sony Playstaion 5 slim 1 tb", "Плейстейшин 5 продам", "Sony PlayStation 5Slim", "بلايستيشن 5 سليم 825GB",
    "Máy chơi game Sony PlayStation 5 trắng đen", "Игровая приставка PlayStation 5 Slim 1tb+ Gta 6 Ultimate Edition",
    "Original PlayStation 5 Disc Edition w/ Controller", "Neuve - Avec une manette - PlayStation 5 Digital", "Sony PlayStation 5 box 1tb"])
def test_spelling_from_all_countries(title):
    assert compare.relevant(title, "PlayStation 5", [])


@pytest.mark.parametrize("title", [
    "PS5 DO 700E ODKUP 031", "SELL YOUR NEW USED PS5 XBOX", "შევიძენ Playstation 5", "LG UltraGear G8s Gaming Monitor OLED 4K PC PS5",
    "Đĩa game PlayStation 5", "العاب بلايستيشن 5", "PS5 ソフト", "Sony PS4/PS5: Dark Souls"])
def test_foreign_junk(title):
    assert not compare.relevant(title, "PlayStation 5", [])


@pytest.mark.parametrize("title", ["iPhone 13 Black 99% B+ #1", "iPhone 13 128gb+ зарядка", "IPhone 13, Б/у, 128 ГБ, Белый, Чехол, 79 %"])
def test_grade_and_kit_are_not_another_model(title):
    assert compare.relevant(title, "iPhone 13", [])


def test_plus_still_matters():
    assert not compare.relevant("Samsung S24+ 256gb", "samsung s24", [])
    assert not compare.relevant("Чехол, стекло, защита, iPhone 13", "iPhone 13", [])


def test_switch_two_is_another_console():
    assert compare.relevant("Nintendo Switch OLED", "nintendo switch", [])
    assert compare.relevant("Nintendo Switch 2 джойстика", "nintendo switch", [])
    assert compare.relevant("Nintendo Switch 有機ELモデル ホワイト", "nintendo switch", [])
    assert not compare.relevant("Nintendo Switch 2 Mario Kart World", "nintendo switch", [])
    assert compare.relevant("Nintendo Switch 2 Mario Kart World", "nintendo switch 2", [])
    assert not compare.relevant("Nintendo Switch, 2 joy-con", "nintendo switch 2", [])


def test_xbox_series_letter():
    assert compare.relevant("Xbox Series S / Xbox Series X в наличии", "Xbox Series X", [])
    assert compare.relevant("Xbox Series X|S", "Xbox Series S", [])
    assert not compare.relevant("Xbox Series S, Hyper X Headset", "Xbox Series X", [])
    assert not compare.relevant("Busco Xbox Series X", "Xbox Series X", [])


def test_gift_is_not_the_item():
    assert not compare.relevant("iPhone 15 Pro 128 GB + AirPods Fast Charger", "AirPods Pro", [])
    assert compare.relevant("Наушники для iPhone AirPods Pro", "AirPods Pro", [])
    assert compare.relevant("AirPods Pro 2 для iPhone", "AirPods Pro", [])
    assert compare.relevant("iPhone 15 Pro + AirPods", "iPhone 15 Pro", [])
    assert not compare.relevant("Apple AirPods Pro 2 lewa słuchawka", "AirPods Pro", [])
