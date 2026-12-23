"""«WTB iPhone 13» и «сотиб оламан» это покупка, а не продажа."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize("title", ["WTB iPhone 13", "Want to buy iPhone 13", "iPhone 13 сотиб оламан",
                                   "iPhone 13 сатып аламын"])
def test_wanted_dropped(title):
    assert not relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", ["iPhone 13 - looking for quick sale", "iPhone 13 128GB unlocked"])
def test_sale_kept(title):
    assert relevant(title, "iphone 13", [])
