"""«Note20», «Pixel7Pro», «iPad10» слитно разбираются как модель с номером."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("Samsung Galaxy Note20 Ultra 256GB", "galaxy note 20 ultra"),
    ("Google Pixel7Pro 128GB", "pixel 7 pro"),
    ("Apple iPad10 64GB", "ipad 10"),
    ("Apple Watch8 45mm", "apple watch 8"),
])
def test_glued_brand_and_number(title, query):
    assert relevant(title, query, [])


def test_notebook_untouched():
    assert relevant("Notebook HP 15", "notebook hp", [])


def test_note20_has_generation():
    from lotvizor import match

    assert match.generation("Galaxy Note20 Ultra") == match.generation("Galaxy Note 20 Ultra") == "samsung:20"
    assert not relevant("Galaxy Note20 Ultra", "galaxy note 10", [])
