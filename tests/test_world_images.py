from __future__ import annotations

import pytest

from lohvizor.sources import world


@pytest.mark.parametrize(("value", "want"), [
    ("https://img.x/1.jpg", ["https://img.x/1.jpg"]),  # строка, а не список: раньше разбиралась на буквы
    (["//cdn.x/a.jpg", "/p/b.jpg"], ["https://cdn.x/a.jpg", "https://site.x/p/b.jpg"]),
    ([{"url": "https://i/1.jpg"}, {"small": "https://i/s.jpg", "large": "https://i/l.jpg"}],
     ["https://i/1.jpg", "https://i/l.jpg"]),
    ([{"w": 100}, None, "", "data:image/png;base64,xx", "https://i/1.jpg", "https://i/1.jpg"], ["https://i/1.jpg"]),
    ({"@type": "ImageObject", "contentUrl": "https://i/c.jpg"}, ["https://i/c.jpg"]),  # schema.org
    (None, []),
])
def test_pictures(value, want):
    assert world._pictures(value, "https://site.x/item/1") == want


def test_schema_aggregate_offer_price():
    html = ('<script type="application/ld+json">{"@type": "ItemList", "itemListElement": [{"item": {'
            '"name": "iPhone 13", "url": "https://x/1", "image": {"contentUrl": "https://x/1.jpg"},'
            '"offers": {"@type": "AggregateOffer", "lowPrice": "450", "priceCurrency": "EUR"}}}]}</script>')
    site = world.SITES["vendora"]
    (item,) = world.parse(html, site)
    assert (item.price, item.currency, item.images) == (450.0, "EUR", ["https://x/1.jpg"])
