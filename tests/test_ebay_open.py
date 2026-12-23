"""eBay без ключа: открытая выдача через переводчик."""
from __future__ import annotations

from lohvizor.sources import ebay

PAGE = """
<ul><li class="s-card"><a class="s-card__link" href="https://www-ebay-com.translate.goog/itm/227476087828?x=1">
<img src="https://i.ebayimg.com/images/g/o1Q/s-l500.jpg"><div class="s-card__title">Sony PS5 Slim Digital Opens in a new window</div>
<span class="s-card__price">$789.99</span><div class="s-card__attribute-row">Buy It Now</div></a></li>
<li class="s-card"><a class="s-card__link" href="https://x/itm/123456"><div class="s-card__title">Shop on eBay</div>
<span class="s-card__price">$20.00</span></a></li></ul>
"""


def test_parse_html_skips_ad_and_keeps_item():
    [item] = ebay.parse_html(PAGE)
    assert (item.ext_id, item.price, item.currency) == ("227476087828", 789.99, "USD")
    assert item.url == "https://www.ebay.com/itm/227476087828"
    assert item.title == "Sony PS5 Slim Digital"  # хвост «Opens in a new window» срезан


def test_key_is_optional():
    assert ebay.available()
    assert ebay.token() == "" or ebay.token()
