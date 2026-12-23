"""Сводная проверка поиска «iphone 13» на настоящих по виду названиях с разных площадок.

Каждая строка здесь отдельный случай, который ночью чинили по одному: если правка в одном месте
сломает другое, это будет видно сразу.
"""
import pytest

from lotvizor.compare import relevant

FOUND = [
    "Apple iPhone 13 128GB Midnight", "iPhone 13 128 гб, идеальное состояние", "iPhone 13 128Gb Global version",
    "Срочно продаю iPhone 13", "iPhone 13 б/у, батарея 89%", "iPhone 13 + чехол и стекло в подарок",
    "iPhone 13 со стеклом", "iPhone 13 в коробке", "iPhone 13 128 ideal holatda", "iPhone 13 128 gb sotiladi",
    "iPhone 13 yangi, korobka bor", "iPhone 13, торг, обмен", "iPhone 13 128GB unlocked, mint",
    "iPhone 13 128GB neuwertig mit Hülle", "iPhone 13 128 Go comme neuf", "iPhone 13 128GB stan idealny",
    "Se vende iPhone 13 128GB", "iPhone 13 128GB - looking for quick sale", "iPhone 13 128 ГБ (дисплей без царапин)",
    "iPhone 13 не ремонтировался", "iPhone 13 128 eSIM", "iPhone 13 (Product) RED", "IPHONE 13 128",
    "айфон 13 128", "Ayfon 13 128 gb", "iPhone13 128GB", "iPhone 13 128 + AirPods",
]
DROPPED = [
    "Чехол iPhone 13", "Стекло на iPhone 13", "iPhone 13 на запчасти", "Куплю iPhone 13", "iPhone 13 Pro",
    "iPhone 13 mini", "iPhone 13 Pro Max", "Муляж iPhone 13", "Ремонт iPhone 13", "iPhone 13 донор",
    "WTB iPhone 13", "Coque iPhone 13", "Hülle für iPhone 13", "iPhone 130", "Шлейф iPhone 13",
    "iPhone 13 uchun chexol", "iPhone 13 kaputt",
]


@pytest.mark.parametrize("title", FOUND)
def test_found(title):
    assert relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", DROPPED)
def test_dropped(title):
    assert not relevant(title, "iphone 13", [])


GALAXY_FOUND = ["Samsung Galaxy S23 8/256", "Samsung S23 256GB", "Galaxy S23 5G", "Галакси S23 128",
                "Samsung S23 yangi", "Samsung Galaxy S23 Phantom Black, идеал", "Samsung S23 + чехол",
                "Se vende Samsung Galaxy S23", "Samsung Galaxy S23 Dual SIM 256 Go"]
GALAXY_DROPPED = ["Samsung S23 Ultra", "Samsung S23+", "Galaxy S23 FE", "Samsung S22", "Чехол Samsung S23",
                  "Samsung S23 на запчасти", "Стекло Galaxy S23", "Samsung S230", "Galaxy Tab S8"]
CAR_FOUND = ["Chevrolet Cobalt 2020", "Шевроле Кобальт 2021", "Kobalt 2019 yil", "Cobalt AT, 2022"]
CAR_DROPPED = ["Chevrolet Cobalt аренда", "Диски на Cobalt", "Cobalt на запчасти"]


@pytest.mark.parametrize("title", GALAXY_FOUND)
def test_galaxy_found(title):
    assert relevant(title, "galaxy s23", [])


@pytest.mark.parametrize("title", GALAXY_DROPPED)
def test_galaxy_dropped(title):
    assert not relevant(title, "galaxy s23", [])


@pytest.mark.parametrize("title", CAR_FOUND)
def test_car_found(title):
    assert relevant(title, "кобальт", [])


@pytest.mark.parametrize("title", CAR_DROPPED)
def test_car_dropped(title):
    assert not relevant(title, "кобальт", [])
