"""Живые названия с 42 площадок: что прогон по 93 тысячам объявлений нашёл потерянным или лишним."""
from __future__ import annotations

import pytest

from lohvizor import compare
from lohvizor.config import Search
from lohvizor.sources import kleinanzeigen, world

FITS = [
    ("washing machine", "Portable Washing Machine - 7lb load capacity"),
    ("apple watch 8", "Apple Watch Series 8 45mm GPS Midnight Aluminium Case"),
    ("airpods pro", "Apple AirPods Pro (2nd generation) with MagSafe Charging Case"),
    ("airpods pro", "Apple AirPod Pro"),
    ("airpods pro", "Беспроводной наушники Apple iPhone Airpods pro 2"),
    ("kindle", "Kindle Kids 11 поколение 16Gb + фирменный смарт чехол"),
    ("samsung s23", "Samsung Galaxy S23 5G 256GB mit OVP und Spigen Hülle"),
    ("гитара", "Акустична гітара Taylor 214ce + оригінальний чохол".replace("гітара", "гитара")),
    ("canon eos", "Canon EOS 7D +Lens EF 50 1:1.8"),
    ("стиральная машина", "Пральна машина Whirlpool ЖК дисплей"),
    ("стиральная машина", "Продаю стиральные машинки бу"),
    ("швейная машина", "Швейна машинка SINGER"),
    ("ddr4 16gb", "Пам'ять для ноутбуків DDR4 16Gb Hynix"),
    ("ddr4 16gb", "hynix laptop ram 16gb 2x 8GB DDR4 3200"),
    ("nike air max", "Nike AirMax 95"),
    ("nike air max", "Buty Sneakers Nike_Air_Max_TN_Plus_Biały"),
    ("lego star wars", "lego starwars 75325"),
    ("xbox series s", "x box series s met doos en controller"),
    ("gopro hero 11", "камера go pro hero 11"),
    ("nintendo switch", "Продам nintendo switch 2 ревизии полный комплект"),
    ("volkswagen golf", "VW Golf 5. 2.0 l Benziner"),
    ("samsung s23", "Samsung Galaxy S23, Новый, 256 ГБ, В рассрочку, 1 SIM"),
    ("samsung s23", "Galaxy S23 ラベンダー SAMSUNG SC-51D"),
    ("nähmaschine", "Janome CoverPro 1000CPX Coverstich-Nähmaschine"),
]
ALIEN = [
    ("samsung a54", "Samsung Galaxy A54 5G θήκη κινητού"),
    ("samsung a54", "Samsung A54 puhelimen panssarilasi 2 kpl"),
    ("iphone 13", "Handyhülle IPhone 13 14 Neu"),
    ("iphone 13", "Kryt a ochranné tvrzené sklo na iPhone 13"),
    ("airpods pro", "AirPods Pro 2 / 1 Beskyttelsescover med karabinhage"),
    ("airpods pro", "AirPods Pro charging case only"),
    ("dyson v10", "Нови батерии за Dyson V10"),
    ("honda civic", "Original avgassystem till Honda Civic type r fn2"),
    ("honda civic", "Hot Wheels Honda Civic Si"),
    ("аквариум", "Аквариумные рыбки разных видов"),
    ("canon eos", "ქირავდება ფოტოაპარატი CANON EOS 550D"),
    ("drill", "Cordless Drill + Work Light FOR PARTS"),
    ("iphone 13", "iPhone 13 case with stand"),
    ("nintendo switch", "Nintendo Switch 2 256GB"),
]


@pytest.mark.parametrize(("query", "title"), FITS)
def test_fits(query: str, title: str) -> None:
    assert compare.relevant(title, query, [])


@pytest.mark.parametrize(("query", "title"), ALIEN)
def test_alien(query: str, title: str) -> None:
    assert not compare.relevant(title, query, [])


def test_cars_have_their_own_section() -> None:
    asked: list[str] = []

    class Page:
        text, url = "<html></html>", ""

    class Net:
        def get(self, url: str, **kwargs) -> Page:
            asked.append(url)
            return Page()

    for cars in (True, False):
        list(world.fetch(Net(), Search("x", "honda civic", cars=cars), world.SITES["craigslist_chicago"]))
    assert "cat=cta" in asked[0] and "cat=sss" in asked[-1]
    assert "/s-autos/" in kleinanzeigen.url_for(Search("x", "honda civic", cars=True))
    assert "/s-autos/" not in kleinanzeigen.url_for(Search("x", "honda civic"))


@pytest.mark.parametrize(("query", "car"), [("honda civic", True), ("vw golf", True), ("honda", False), ("генератор honda", False), ("nissan qashqai 2015", True)])
def test_whole_car(query: str, car: bool) -> None:
    assert compare.whole_car(query) is car
