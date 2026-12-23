"""Бренды и модели по-русски находят латинские названия и наоборот."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("Xiaomi Redmi Note 12", "редми нот 12"),
    ("MacBook Air M1 2020", "макбук эйр м1"),
    ("Макбук Аир М1", "macbook air m1"),
    ("Nintendo Switch OLED", "нинтендо свитч"),
    ("Dyson V15 Detect", "дайсон v15"),
    ("iPad Air 5", "айпад эйр 5"),
    ("Apple Watch 8", "эпл вотч 8"),
    ("Huawei P30", "хуавей p30"),
    ("Google Pixel 7", "пиксель 7"),
    ("Xbox Series X", "иксбокс series x"),
    ("Ноутбук HP 15", "noutbuk hp"),
])
def test_russian_names_find_latin(title, query):
    assert relevant(title, query, [])


@pytest.mark.parametrize(("title", "query"), [
    ("MacBook Air M2", "макбук эйр м1"),
    ("Pixel 6", "пиксель 7"),
])
def test_other_models_still_differ(title, query):
    assert not relevant(title, query, [])


@pytest.mark.parametrize(("title", "query"), [
    ("Samsung Galaxy S23", "галакси s23"),
    ("Samsung Galaxy A54", "galaksi a54"),
    ("Televizor Samsung 43", "телевизор samsung"),
    ("Телевизоры Samsung", "televizor samsung"),
    ("Konditsioner Artel 12", "кондиционер artel"),
    ("Muzlatgich Samsung", "холодильник samsung"),
    ("Холодильники LG", "xolodilnik lg"),
    ("Дроны DJI Mini", "дрон dji"),
    ("DJI Mini drone", "дрон dji"),
])
def test_uzbek_latin_and_plurals(title, query):
    assert relevant(title, query, [])
