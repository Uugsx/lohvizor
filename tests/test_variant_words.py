"""FE, Lite и Tab это другие версии: S23 FE и планшет Galaxy Tab S8 не смешиваются с S23 и S8."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query", "keep"), [
    ("Samsung Galaxy S23 FE", "samsung s23", False),
    ("Galaxy S23FE 128", "samsung s23", False),
    ("Samsung Galaxy S23 FE", "samsung s23 fe", True),
    ("Samsung Galaxy S23", "samsung s23 fe", False),
    ("Galaxy Tab S8", "galaxy s8", False),
    ("Galaxy Tab S8", "galaxy tab s8", True),
    ("Samsung Galaxy S8", "galaxy s8", True),
])
def test_variant_words(title, query, keep):
    assert relevant(title, query, []) is keep
