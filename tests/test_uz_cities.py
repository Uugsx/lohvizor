"""Город по-узбекски латиницей («Toshkent», «Samarqand») и «Питер», «Мск» понимаются."""
import pytest

from lohvizor import cities


@pytest.mark.parametrize(("city", "source", "same_as"), [
    ("Toshkent", "olx", "Ташкент"),
    ("Samarqand", "olx", "Самарканд"),
    ("Farg'ona", "olx", "Фергана"),
    ("Farg‘ona", "olx", "Фергана"),
    ("Qo'qon", "olx", "Коканд"),
    ("Buxoro", "olx", "Бухара"),
    ("Питер", "avito", "Санкт-Петербург"),
    ("Мск", "avito", "Москва"),
])
def test_city_names(city, source, same_as):
    assert cities.city_id(city, source) == cities.city_id(same_as, source) is not None


def test_latin_city_finds_cyrillic_listing():
    """«Almaty» находит объявление из «Алматы»: площадки Казахстана пишут город кириллицей."""
    from lohvizor.models import Listing

    def lot(city):
        return Listing(source="olx_kz", ext_id="1", title="x", url="u", price=1, currency="KZT", city=city)

    assert cities.fits("Almaty", lot("Алматы, Медеуский район"))
    assert cities.fits("Shymkent", lot("Шымкент"))
    assert not cities.fits("Almaty", lot("Астана"))


@pytest.mark.parametrize(("want", "place", "source", "fits"), [
    ("Киев", "Київ", "olx_ua", True),
    ("Kyiv", "Київ, Печерський", "olx_ua", True),
    ("Варшава", "Warszawa, Mokotów", "olx_pl", True),
    ("Краков", "Kraków", "olx_pl", True),
    ("Munich", "München", "kleinanzeigen", True),
    ("Киев", "Львів", "olx_ua", False),
    ("Варшава", "Kraków", "olx_pl", False),
])
def test_same_city_in_other_languages(want, place, source, fits):
    from lohvizor.models import Listing

    item = Listing(source=source, ext_id="1", title="x", url="u", price=1, currency="EUR", city=place)
    assert cities.fits(want, item) is fits
