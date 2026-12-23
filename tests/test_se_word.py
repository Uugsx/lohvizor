"""«Se vende iPhone 13» (Vinted.es) и «se bilder» (Blocket) это не iPhone SE."""
import pytest

from lotvizor import match
from lotvizor.compare import relevant


@pytest.mark.parametrize("title", ["Se vende iPhone 13 128GB", "Säljes iPhone 13, se bilder"])
def test_se_word_is_not_model(title):
    assert match.variant(title) == frozenset()
    assert relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", ["iPhone SE 2022 64GB", "Apple Watch SE 44mm"])
def test_real_se(title):
    assert match.variant(title) == {"se"}


def test_se_still_differs_from_plain():
    assert not relevant("iPhone SE 2022", "iphone 13", [])
