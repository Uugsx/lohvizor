"""Странная разметка площадки не должна ронять разбор всей выдачи."""
from __future__ import annotations

from lotvizor.sources import kleinanzeigen, world
from lotvizor.sources.common import day_time


def test_kleinanzeigen_json_ld_list():
    html = ('<article data-adid="7" data-href="/s-anzeige/x/7"><script type="application/ld+json">[{"a": 1}]</script>'
            '<h2>iPhone 13</h2><p>450 € VB</p></article>')
    (item,) = kleinanzeigen.parse(html)
    assert (item.title, item.price) == ("iPhone 13", 450.0)


def test_vinted_image_without_card_does_not_crash():
    html = '<img data-testid="x--image--img" alt="iPhone 13, brand: Apple, 300,00 €, 315,00 €" src="/i.jpg">'
    assert list(world.vinted(html)) == []


def test_impossible_date_is_empty():
    assert day_time("31.02.2026", "Heute", "Gestern", 1) == ""
