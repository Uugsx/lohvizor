"""Пункты 144-177: что продавец написал про обмен по-русски, по-узбекски и на других языках."""
from __future__ import annotations

import time

import pytest

from lohvizor import barter

MINE = "iPhone 14 Pro 128GB"


def read(text, title="iPhone 16", **kw):
    return barter.read(title, text, **kw)


def fit(text, mine, title="Диван угловой"):
    return barter.fit(read(text, title), mine, title)


@pytest.mark.parametrize("text", [
    "Obmen qiziqmas", "Obmen qiziq emas", "obmenga qiziqmayman", "Obmen kerak emas", "Obmen qilmayman", "Obmenga qo'ymayman", "Obmenga qo‘ymayman", "obmen bormi? yoq", "Obmen bormi? Yo‘q",
    "Обмен қизиқмас", "Обмен кизикмас", "Обмен керак эмас", "Обмен килинмайди", "Обмен килмайман", "obmen netu", "Obmen ne interesuet", "Обмен? Нет", "Обмен нету", "Almashmayman", "Obmensiz",
    "Obmen umuman kerak emas", "Obmen taklif qilmang", "bez obmena",
])
def test_144_refusals(text):
    assert read(text).stance == barter.NO
    assert read(text, marked=True).stance == barter.NO


@pytest.mark.parametrize("text", [
    "Obmen bor", "Obmen qiziq bo'lsa yozing", "Обмен? Да, предлагайте", "Obmen bor, arzonga bermayman", "Обмен возможен, торга нет", "Obmen faqat iphonega, boshqasi kerak emas", "Обмен есть. Аккумулятор не менялся",
])
def test_144_consent_stays(text):
    assert read(text).stance == barter.YES


@pytest.mark.parametrize("text", ["Только продажа", "Obmen kerak emas, faqat sotiladi", "Faqat sotiladi", "Факат сотилади"])
def test_145_sale_only_beats_the_mark(text):
    assert read(text, marked=True).stance == barter.NO


@pytest.mark.parametrize("text", ["Obmen faqat pulga", "Обмен только на деньги", "Обмен на деньги", "Обмен факат пулга"])
def test_146_for_money_is_not_a_swap(text):
    assert read(text).stance == barter.NO


@pytest.mark.parametrize(("text", "wants"), [
    ("Obmen bor, ustiga 3 mln beraman", ""), ("Обмен бор, устига 2 млн бераман", ""), ("Obmen 15 pro max ga", "15 pro max"), ("Obmen bor 16 ga", "16"),
    ("Obmen iPhone 15 ga ustiga beraman", "iPhone 15"), ("Obmenga xbox ham oliman", "xbox"), ("Обмен на ps5 + доплата", "ps5"), ("Обмен баш на баш", ""),
    ("Obmen ham bor, 14 pro ga", "14 pro"), ("Obmen qilaman pristavkaga", "pristavka"), ("Obmen bor ustiga 1.5 mln beraman iphone 15 ga", "iphone 15"),
    ("Обмен на айфон, сверху дам 300 тыс", "айфон"), ("Обмен на ps5 +500$", "ps5"),
    ("Obmen bor Iphone va Samsung S laga", "Iphone va Samsung S"), ("obmen 14 pro / max larga", "14 pro / max"),
])
def test_147_tails_are_not_wishes(text, wants):
    offer = read(text, "Диван угловой")
    assert (offer.stance, offer.wants) == (barter.YES, wants) and offer.anything == (not wants)


@pytest.mark.parametrize(("title", "text", "mine", "level"), [
    ("Samsung S21", "Обмен на 14 про", MINE, "exact"), ("Samsung S21", "Obmen bor 14 pro ga", MINE, "exact"), ("Samsung S21", "Обмен на s23 и выше", "Samsung Galaxy S24", "fits"),
    ("Диван", "Обмен на айфон не ниже 13", "iPhone 12", "other"), ("Диван", "Обмен на айфон не ниже 13", "iPhone 14", "fits"), ("Диван", "Обмен на айфон от 13", "iPhone 14", "fits"),
    ("Диван", "Обмен на s23 и выше", "Samsung Galaxy S22", "other"), ("iPhone 12", "Obmen 15 dan yuqori", "iPhone 16", "fits"), ("iPhone 12", "Обмен на 13 или 14", "iPhone 13", "exact"),
    ("Xiaomi 13", "Обмен на 14 про", "Xiaomi 14 Pro", "exact"), ("Диван", "Обмен на Samsung A23", "Samsung Galaxy S23", "close"),
])
def test_148_bare_model_and_floor(title, text, mine, level):
    assert barter.fit(read(text, title), mine, title) == level


@pytest.mark.parametrize("text", [
    "Обмен на что угодно", "Обмен на всё", "Обмен на все", "Obmen bor, istalgan narsaga", "Обмен на равноценный", "Обмен ключ в ключ", "Обмен на любую вещь",
])
def test_149_anything(text):
    offer = read(text)
    assert offer.stance == barter.YES and not offer.wants and offer.anything and barter.fit(offer, "Диван", "iPhone 16") == "any"


def test_149_even_keeps_the_wish():
    offer = read("Обмен ключ в ключ на 15", "iPhone 14")
    assert (offer.wants, offer.pay) == ("15", barter.EVEN)
    assert fit("Обмен на айфон или на что угодно", "Диван") == "any"


@pytest.mark.parametrize(("text", "pay", "amount", "currency"), [
    ("Obmen bor, pul qo'shaman", "them", 0, ""), ("Obmen bor ustidan pul beraman", "them", 0, ""), ("Обмен, доплатите 300 тысяч", "you", 300_000, ""),
    ("Обмен с доплатой 1,5 млн с вашей стороны", "you", 1_500_000, ""), ("Obmen 2 mln ustiga", "both", 2_000_000, ""), ("Obmen bor, ustiga 1.5 mln beraman", "them", 1_500_000, ""),
])
def test_150_who_pays(text, pay, amount, currency):
    offer = read(text)
    assert (offer.stance, offer.pay, offer.amount, offer.currency) == (barter.YES, pay, amount, currency)


def test_150_only_this_one():
    assert read("Obmen faqat iPhone ga").strict and not read("Obmen iPhone ga").strict
    offer = read("Другие варианты не предлагать, обмен на 16", "iPhone 15")
    assert (offer.stance, offer.wants, offer.strict) == (barter.YES, "16", True)
    assert read("Рассмотрю другие варианты обмена").stance == barter.YES


@pytest.mark.parametrize(("text", "stance"), [
    ("Айырбас керек емес", "no"), ("Айырбас бар", "yes"), ("Алмашам", "yes"), ("Алмашуу бар", "yes"), ("Алмаштырам", "yes"), ("Almashtirish mumkin", "yes"), ("Almashinaman", "yes"),
    ("Pas d'échange", "no"), ("Pas d’échange", "no"), ("Échange possible", "yes"), ("Tausch ausgeschlossen", "no"), ("Ekran almashtirilgan", ""), ("Ekran almashtirish mumkin", ""),
])
def test_166_other_languages(text, stance):
    assert read(text).stance == stance


@pytest.mark.parametrize("text", [
    "Obmen tenga teng", "Obmen tengma teng", "Обмен бор, тенгма тенг", "Обмен 1 в 1", "Obmen 1 ga 1", "Обмен ключ на ключ", "Отдам ключ в ключ", "Обмен без доплат с обеих сторон",
])
def test_167_even(text):
    offer = read(text)
    assert (offer.stance, offer.pay, offer.wants) == (barter.YES, barter.EVEN, "")


def test_167_turnkey_flat_is_not_a_swap():
    assert read("Сдам дом под ключ", "Дом").stance == "" and read("Ремонт под ключ в ключевом районе", "Дом").stance == ""


@pytest.mark.parametrize(("text", "pay", "amount", "currency"), [
    ("Обмен, сверху дам 300 тыс", "them", 300_000, ""), ("Обмен плюс сверху 300к", "both", 300_000, ""), ("Обмен +500$", "both", 500, "USD"), ("Обмен 500 у.е. сверху с вас", "you", 500, "USD"),
    ("Obmen, farqini beraman", "them", 0, ""), ("Obmen, farqini olaman", "you", 0, ""), ("Обмен, фарқини бераман", "them", 0, ""), ("Obmen raznitsani beraman", "them", 0, ""),
    ("Obmen dopplata qilaman", "them", 0, ""), ("Obmen dopolnitelno 200$", "both", 200, "USD"), ("Обмен, доплачиваю", "them", 0, ""), ("Обмен с доплатой в мою сторону", "you", 0, ""),
    ("Обмен с доплатой в вашу сторону", "them", 0, ""), ("Обмен, мне доплата", "you", 0, ""), ("Обмен с доплатой в обе стороны", "both", 0, ""),
    ("Обмен. Звонить +998901234567", "", 0, ""), ("Обмен. Сверху есть царапина", "", 0, ""),
])
def test_168_surcharge(text, pay, amount, currency):
    offer = read(text)
    assert (offer.stance, offer.pay, offer.amount, offer.currency) == (barter.YES, pay, amount, currency)


@pytest.mark.parametrize(("text", "mine", "level"), [
    ("Обмен на стиральную машину", "Chevrolet Cobalt 2020", "other"), ("Обмен на посудомоечную машину", "Chevrolet Cobalt 2020", "other"), ("Obmen kir yuvish mashinaga", "Chevrolet Cobalt 2020", "other"),
    ("Обмен на стиральную машину", "Стиральная машина LG", "fits"), ("Обмен на машину", "Chevrolet Cobalt 2020", "fits"), ("Обмен на легковую машину", "Lada Granta", "fits"),
    ("Обмен на куртку", "Куртка зимняя", "exact"), ("Обмен на шубу", "Шуба норковая", "exact"), ("Обмен на коляску", "Коляска Cybex", "exact"), ("Обмен на кроватку", "Кроватка детская", "exact"),
    ("Обмен на кухню", "Кухня угловая", "exact"), ("Обмен на ладу", "Lada Granta", "fits"), ("Обмен на детскую коляску", "Коляска Cybex", "fits"), ("Обмен на куртку", "Коляска Cybex", "other"),
    ("Обмен на джойстик", "Геймпад DualSense", "fits"), ("Обмен на джойстик", "PlayStation 5 два джойстика", "other"), ("Обмен на найки", "Кроссовки Nike", "fits"), ("Обмен на канон", "Canon EOS R6", "fits"),
    ("Обмен на кроссовер", "Chevrolet Tracker", "fits"), ("Обмен на кроссовер", "Chevrolet Cobalt", "other"), ("Обмен на электромобиль", "BYD Song Plus", "fits"), ("Обмен на электромобиль", "Chevrolet Cobalt", "other"),
])
def test_169_kinds_and_cases(text, mine, level):
    assert fit(text, mine) == level


@pytest.mark.parametrize(("text", "mine", "level"), [
    ("Обмен на Нексия 3", "Chevrolet Cobalt 2020", "close"), ("Обмен на Камри", "Chevrolet Cobalt 2020", "close"), ("Обмен на Камри 70", "Toyota Camry 50", "close"), ("Обмен на Камри 70", "Toyota Camry 70", "exact"),
    ("Обмен на Кобальт 2020 и выше", "Chevrolet Cobalt 2018", "close"), ("Обмен на Кобальт 2020 и выше", "Chevrolet Cobalt 2022", "exact"), ("Обмен на Малибу", "Chevrolet Malibu", "exact"),
    ("Обмен на Малибу", "Chevrolet Cobalt", "close"), ("Обмен на авто не старше 2015", "Chevrolet Cobalt 2010", "close"), ("Обмен на Шевроле", "Chevrolet Cobalt", "fits"), ("Обмен на Мерседес", "Chevrolet Cobalt", "other"),
    ("Обмен на 2 комнатную", "2-комнатная квартира, 54 м²", "exact"), ("Обмен на 2 комнатную", "1-комнатная квартира, 34 м²", "close"), ("Обмен на 2 комнатную", "3-комнатная квартира, 74 м²", "close"),
    ("Обмен на трёшку", "3-комнатная квартира, 74 м²", "exact"), ("Обмен на квартиру", "3-комнатная квартира, 74 м²", "fits"), ("Обмен на квартиру", "Chevrolet Cobalt", "other"),
])
def test_170_cars_and_flats(text, mine, level):
    assert fit(text, mine) == level


@pytest.mark.parametrize(("text", "wants"), [("Obmen Gentraga", "Gentra"), ("Obmen Matizga", "Matiz"), ("Almashaman kurtkaga", "kurtka"), ("Obmen bor noutbukka", "noutbuk"), ("Обмен телефонга", "телефон")])
def test_171_uzbek_dative(text, wants):
    assert read(text, "Диван угловой").wants == wants


def test_176_long_text_is_quick():
    def spent(size):
        text = ("обмен нет " * size)[:size]
        began = time.perf_counter()
        read(text)
        read("обмен на айфон " * (size // 15))
        return time.perf_counter() - began
    spent(1000)
    assert spent(32_000) < 0.5  # раньше 8 000 знаков разбирались секунду
