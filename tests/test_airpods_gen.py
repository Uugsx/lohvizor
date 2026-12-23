"""AirPods 2, AirPods 3 и AirPods Pro 2 это разные товары: поколение и линейка различаются."""
import pytest

from lotvizor import match
from lotvizor.compare import relevant


def test_airpods_generation():
    assert match.generation("AirPods 2") == match.generation("AirPods Pro 2nd generation") == "airpods:2"
    assert match.generation("Apple AirPods 3") == "airpods:3"


@pytest.mark.parametrize(("title", "query", "ok"), [
    ("AirPods 2", "airpods 2", True),
    ("AirPods Pro 2 USB-C", "airpods pro 2", True),
    ("AirPods Pro 2", "airpods 2", False),
    ("AirPods 3", "airpods 2", False),
])
def test_airpods_search(title, query, ok):
    assert relevant(title, query, []) is ok
