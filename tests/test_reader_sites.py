"""Площадки, закрытые для программ, идут через читалку: страницу и разбор проверяем без сети."""
from __future__ import annotations

from lohvizor import sources


class Fake:
    """Подставной загрузчик: помнит адреса и отдаёт заданную страницу."""

    def __init__(self, text: str) -> None:
        self.text, self.urls = text, []

    def get(self, url, **kw):
        self.urls.append(url)
        return type("R", (), {"text": self.text, "status_code": 200})()


CARD = "### [PS5](https://www.njuskalo.hr/x/ps5-oglas-8)\n\n[![Image 1](https://i/1.jpg)](https://www.njuskalo.hr/x/ps5-oglas-8)649 €\n\n21.12.2026.Krnjevo - Rijeka b btri\n"


def test_njuskalo_goes_through_reader(monkeypatch):
    page = Fake(CARD + " " * 4000)
    monkeypatch.setattr(sources.world, "fetch", sources.world.fetch)
    items = list(sources.fetch("njuskalo", page, sources.simple_search("njuskalo", "ps5", 5)))
    assert page.urls[0].startswith("https://r.jina.ai/https://www.njuskalo.hr/")
    [lot] = items
    assert (lot.ext_id, lot.price, lot.city) == ("8", 649.0, "Krnjevo - Rijeka")  # продавец не попал в город


def test_vinted_country_uses_its_own_domain():
    text = ("![Image 1: iPhone 13, 128GB, brand: Apple, condition: Good, 1,250.00 £, 1,300.00 £]"
            "(https://images1.vinted.net/t/1.webp)\n\n"
            "[](https://www.vinted.co.uk/items/9-iphone-13?referrer=catalog)\n" + " " * 4000)
    page = Fake(text)
    [lot] = list(sources.fetch("vinted_uk", page, sources.simple_search("vinted_uk", "iphone 13", 5)))
    assert page.urls[0].startswith("https://r.jina.ai/https://www.vinted.co.uk/catalog")
    assert (lot.source, lot.price, lot.currency) == ("vinted_uk", 1250.0, "GBP")
