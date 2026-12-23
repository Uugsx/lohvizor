"""Описание объявления: настоящие фразы продавцов, в том числе те, что похожи на поломку, но ею не являются."""
import pytest

from lotvizor import flags, flip

from .test_flip import lot, market


@pytest.mark.parametrize(("text", "kind"), [
    ("Телефон требует ремонта — на экране имеются пятна и блики, а также заметные трещины", "broken"),
    ("Экран под замену, плата не залитая", "broken"),
    ("рабочий, но при падении треснул экран", "broken"),
    ("экран не большая трещина в углу на работу не влияет", "broken"),
    ("Без коробки, экран разбит", "broken"),
    ("Разбит экран, дефектов корпуса нет", "broken"),
    ("Face ID не работает", "broken"),
    ("Aybi yo faqat orqa shishasi singan", "broken"),
    ("Продаю свой айфон в заблокированом состоянии", "locked"),
    ("iPhone 15 Pro Max. BYPASS", "locked"),
    ("Apple AirPods Pro 3 Original — кейс + правый наушник", "partial"),
    ("Нет левого наушника", "partial"),
    ("Мониторные наушники Akg k44. Барахлит штекер, в остальном в порядке", "broken"),
    ("Наушники Akg, Denon, Philips\nTechnics в отличном состоянии цена 5500. Sony Mdr цена 4400 фото по запросу", "several"),
    ("Продам футляр-аккумулятор Samsung Buds+. Он рабочий, проверено до потери самих наушников", "partial"),
    ("Наушники samsung akg проводные type c оптом 1:1", "fake"),
    ("Полная копия, не отличить", "fake"),
    ("Внутренняя часть с дефектом", "defect"),
    ("меняли только заднее стекло", "repaired"),
    ("аккум менялся, стоит реплика отличная", "repaired"),
    ("Ekran almashgan", "repaired"),
    ("Батарея 74%", "battery"),
    ("Цена со скидкой по трейд-ину", "credit"),
    ("Global под заказ 2-6 дней", "order"),
])
def test_found(text, kind):
    assert kind in dict(flags.find(text)), flags.find(text)


@pytest.mark.parametrize("text", [
    "экран без дефектов", "без дефектов на экране", "Устройство без функциональных дефектов", "(без дефектов)",
    "без сколов, царапин и трещин", "Телефон без выгорания, дефектов на экране и корпусе", "оригинальный экран без выгораний",
    "Работает исправно, не требует ремонта", "стекло не разбито нет трещин", "Акб 88% менять не нужно",
    "Никогда не роняла, даже стекло не меняла", "на экране трещины на защитке, сам экран целый",
    "Бывает, приедете, а там телефон с дефектами", "Версия Neverlock (не залочен)", "Загрузчик разблокированный",
    "Поможем установить заблокированные приложения", "Рассрочку тоже есть", "Рассрочка 0-0-36 мес.",
    "Рассрочка без первоначального взноса", "Айби ва дефекти йўқ", "В наличии и под заказ", "Батарея 100%", "", "Левый и правый наушник работают",
])
def test_not_a_problem(text):
    assert flags.find(text) == ()


def test_broken_is_neither_a_find_nor_a_price():
    broken = lot(1, description="Разбит экран")
    good = lot(2)
    ruined = [(lot(50 + n, description="На запчасти"), 20) for n in range(6)]
    found = flip.find([(broken, 60), (good, 80), *market(100), *ruined], {})
    assert [x.ext_id for x, _ in found] == ["2"]
    assert found[0][1]["sell_rub"] == 100


def test_trust_levels():
    def deal(buy, count, **kw):
        return flip.estimate(lot(1, **kw), buy, market(100, count), {})
    assert (deal(80, 20)["trust"], deal(80, 20)["why"]) == ("high", [])
    assert (deal(80, 6)["trust"], deal(80, 6)["why"]) == ("medium", ["few"])
    assert (deal(30, 20)["trust"], deal(30, 20)["why"]) == ("low", ["cheap"])
    assert deal(80, 20, description="Меняли дисплей")["why"] == ["flags"]
