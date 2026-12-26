"""Живые названия, на которых прогон 50 разных запросов нашёл промахи отбора."""
from __future__ import annotations

import pytest

from lohvizor import compare, sources
from lohvizor.config import Search
from lohvizor.models import Listing
from lohvizor.normalize import latin_query
from lohvizor.sources import olx

FITS = [
    ("samsung s23 ultra", "Samsung s 23 ultra 12gb 256 gb"),
    ("samsung s23 ultra", "S23 Ultra vetnam orginal"),
    ("самокат электрический", "Электросамокат, Kugoo, Б/у"),
    ("электросамокат", "Самокат электрический Xiaomi"),
    ("самокат", "Электросамокат Kugoo"),
    ("шуруповерт makita", "MAKITA Дрель-шуруповерт аккумуляторная"),
    ("шуруповерт makita", "Шурупаверт Макита"),
    ("ноутбук lenovo", "Lenovo IdeaPad 5 Pro Ryzen 5 / 16 GB"),
    ("ноутбук lenovo", "Продам ноутбук lenova"),
    ("ноутбук hp", "Ноутбук НР 15, 8GB"),  # НР русскими буквами
    ("робот пылесос", "Робот-пилосос Roborock Q5 Pro"),
    ("диван угловой", "Угловые диваны на заказ"),
    ("зимние шины r16", "Шины зимные размер 205/65/R16"),
    ("коляска", "Bolalar kolyaskasi"),
    ("bosch akkuschrauber", "Bosch IXO Akku-Schrauber mit Tasche"),
    ("ekspres delonghi", "De'Longhi ECAM 23.420.SB Magnifica S"),
    ("sony wh-1000xm5", "Sony WH1000XM5 Over-Ear"),
    ("sony wh-1000xm5", "SONY WH 1000 XM 5 S Kopfhörer"),
    ("nintendo switch oled", "Nintendo switch oled z grami i etui"),
    ("ps4", "Продам плейстейщен 4"),
    ("dyson v11", "Пылесос Dyson V11 Absolute"),
    ("dyson v11", "Dyson V11 Absolute, все насадки, щетка"),
    ("dyson", "Dyson Стайлер Airwrap Complete Long HS05 6 насадок с кейсом"),
    ("dyson v11", "Акумуляторний пилосос Dyson V11 (SV14) моторний блок"),
    ("dyson v11", "Dyson V11 Outsize, HEPA фильтр, док-станция"),
    ("xiaomi 13", "Xiaomi 13 8/256"),
    ("redmi 13", "Xiaomi Redmi 13 8/256"),
    ("ddr5 32gb", "Kingston FURY DDR5 32GB (2x16GB) 6000MHz"),
    ("ddr5 32gb", "Память DDR5 2x16Gb 5600MHz 32"),
    ("монитор 27", "MONITOR Alfa Tech 27 дюймов"),
    ("монитор 27", "Монитор Samsung 27 для игрового ПК"),
    ("canon r6", "Canon EOS R6 Body"),
    ("toyota camry 70", "Продам Тойота КАМРИ 70"),
    ("samsung s23", "Смартфон от Samsung S23"),
]
ALIEN = [
    ("dyson v11", "Акумулятор Dyson V11 25.2V 3900mAh"),
    ("dyson v11", "Щетка Dyson v10 v11 v12 v14"),
    ("dyson v11", "Фільтр для пилососа Dyson V11"),
    ("dyson v11", "Dyson V7 (SV11)"),
    ("dyson v11", "HEPA фільтр для пилососу, 126*90 мм Dyson V11, SV14, V15"),
    ("dyson v11", "Кнопка Клавиша включения Dyson V10/V11 SV12 SV14"),
    ("dyson v11", "Блок питания, блок живлення Dyson v10, v11"),
    ("xiaomi 13", "Смартфон Xiaomi Redmi 13, 8/256"),
    ("xiaomi 13", "Xiaomi 13T 8/256"),
    ("ddr5 32gb", "Kingston Fury DDR5 96GB (2×48) 6000 MHz CL32"),
    ("ddr5 32gb", "Память DDR5 16GB 6000 МГц CL40 KF560C32"),
    ("монитор 27", "Компьютер + монитор 27, i5 13400"),
    ("монитор", "Наушники AKG K240 Monitor 600 Ом"),
    ("rtx 3070", "Ігрова Збірка на Ryzen 5 3600 та RTX 3070"),
    ("canon r6", "Canon EOS R6 mark ll 24-105L"),
    ("canon r6", "Клітка Puluz для Sony FX3, Canon R5 R6"),
    ("ipad air", "Клавіатура Apple Magic Keyboard iPad Air"),
    ("xbox series x", "PlayStation Ps 5 Pro 2TB Zam Ps 4 Xbox One Series X"),
    ("коляска", "Инвалидная коляска в хорошем состоянии"),
    ("toyota camry 70", "Двигатель от Camry 70"),
    ("хендай соната", "Поршень от Хундай Соната"),
    ("toyota camry 70", "Задние фонари Toyota Camry 70"),
    ("шуруповерт makita", "Аккумулятор для шуруповерта Makita"),
    ("ноутбук lenovo", "Lenovo Legion Go 512"),
]


@pytest.mark.parametrize(("query", "title"), FITS)
def test_fits(query: str, title: str) -> None:
    assert compare.relevant(title, query, [])


@pytest.mark.parametrize(("query", "title"), ALIEN)
def test_alien(query: str, title: str) -> None:
    assert not compare.relevant(title, query, [])


class Api:
    """Ответы OLX: в разделе машин либо есть объявления, либо пусто."""

    def __init__(self, in_cars: int) -> None:
        self.in_cars, self.asked = in_cars, []

    def get_json(self, url: str, params: dict, headers: dict) -> dict:
        self.asked.append(params.get("category_id"))
        total = self.in_cars if params.get("category_id") else 1
        offers = [{"id": 10 + i, "title": "Toyota Camry 70", "url": "https://www.olx.kz/d/x", "status": "active",
                   "params": [{"key": "price", "value": {"value": 9000000, "currency": "KZT"}}]} for i in range(total)]
        return {"data": offers[params["offset"]:], "metadata": {"total_elements": total}}


@pytest.mark.parametrize(("in_cars", "asked"), [(2, [108]), (0, [108, None])])
def test_cars_section(in_cars: int, asked: list) -> None:
    api = Api(in_cars)
    found = list(olx.fetch(api, Search("x", "toyota camry 70", cars=True), olx.SITES["olx_kz"]))
    assert api.asked[:len(asked)] == asked and found


def test_other_goods_everywhere() -> None:
    api = Api(0)
    assert list(olx.fetch(api, Search("x", "iphone 13"), olx.SITES["olx_kz"])) and api.asked == [None]


@pytest.mark.parametrize(("query", "latin"), [
    ("хендай соната", "hyundai sonata"), ("хонда фит 2008", "honda fit 2008"), ("самсунг а54", "samsung a54"), ("робот пылесос", ""), ("ноутбук", ""), ("iphone 13", "")])
def test_latin_query(query: str, latin: str) -> None:
    assert latin_query(query) == latin


def search(tmp_path, monkeypatch, query: str, answer, site: str = "somon") -> tuple[dict, list[str]]:
    from lohvizor.db import Db
    from tests.test_smoke import make_cfg

    asked: list[str] = []

    def fetch(key, fetcher, wanted, **kwargs):
        asked.append(wanted.query)
        return iter(answer(len(asked), wanted.query))

    class Rates:
        def rates(self) -> dict:
            return {}

        def to_rub(self, amount, currency):
            return amount * 7 if amount else None

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(compare, "AGAIN", 0)
    cfg = make_cfg(tmp_path)
    return compare.run(cfg, Db(cfg.db), Rates(), None, None, query, [site])["markets"][0], asked


def car(title: str, n: int) -> Listing:
    return Listing(source="somon", ext_id=str(n), title=title, url="https://somon.tj/x", price=79000 + n, currency="TJS", raw={})


def test_asks_again_in_latin(tmp_path, monkeypatch) -> None:
    row, asked = search(tmp_path, monkeypatch, "хендай соната", lambda n, q: [car("Hyundai Sonata, 2015", 1)] if q.isascii() else [Listing(source="somon", ext_id="2", title="Магнитафон хундай соната", url="https://somon.tj/y", price=550, currency="TJS", raw={})])
    assert asked == ["хендай соната", "hyundai sonata"] and row["count"] == 1


def test_no_second_question_when_found(tmp_path, monkeypatch) -> None:
    row, asked = search(tmp_path, monkeypatch, "хендай соната", lambda n, q: [car(f"Hyundai Sonata, {2000 + i}", i) for i in range(12)])
    assert asked == ["хендай соната"] and row["count"] == 12


def test_lost_connection_is_asked_twice(tmp_path, monkeypatch) -> None:
    def answer(n: int, query: str) -> list[Listing]:
        if n == 1:
            raise RuntimeError("failed: Failed to perform, curl: (7) Failed to connect")
        return [car("Honda Civic, 2008", 1)]
    row, asked = search(tmp_path, monkeypatch, "honda civic", answer)
    assert len(asked) == 2 and row["count"] == 1 and not row["error"] and not row["partial"]


def test_avito_is_not_asked_twice(tmp_path, monkeypatch) -> None:
    _, asked = search(tmp_path, monkeypatch, "хендай соната", lambda n, q: [], site="avito")
    assert asked == ["хендай соната"]
