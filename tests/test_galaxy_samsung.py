"""Galaxy это Samsung: продавцы пишут то одно, то другое, то оба слова."""
import pytest

from lohvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("Samsung S23 Ultra", "galaxy s23 ultra"),
    ("Galaxy S23 Ultra 256", "samsung s23 ultra"),
    ("Samsung Galaxy A54", "galaxy a54"),
    ("Галакси S23", "samsung s23"),
])
def test_galaxy_is_samsung(title, query):
    assert relevant(title, query, [])


def test_other_model_still_differs():
    assert not relevant("Galaxy S22", "galaxy s23", [])
