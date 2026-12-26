"""«iphone 16» на OLX: нужные объявления лежат глубже первой страницы, а соседние модели не подмешиваются."""
from types import SimpleNamespace

import pytest

from lohvizor import compare, match, sources
from lohvizor.models import Listing


@pytest.mark.parametrize("title", [
    "Iphone 16 128 gb", "Айфон 16", "16 айфон идеал", "iPhone 16 обмен есть", "Обмен iPhone 16 на Samsung",
    "Срочно iPhone 16 обмен на S24", "iPhone 16 Pink 128 GB"])
def test_plain_model_stays(title):
    assert compare.relevant(title, "iphone 16", [])


@pytest.mark.parametrize("title", [
    "Apple iPhone 16e", "Iphone 16E Идеал 128 гб", "iPhone 6 16gb 78 yomks", "Iphone 4 16gb Рабочи",
    "Tigr 150kub abmen qlad 16prolaga iphone", "Скутер Honda 150 обмен на iphone 16",
    "Apple iPad 11, 2025 A16, Silver, iPhone 17", "Iphone 16 ProMax256"])
def test_other_goods_leave(title):
    assert not compare.relevant(title, "iphone 16", [])


def test_16e_is_found_by_its_own_name():
    assert compare.relevant("Apple iPhone 16e 128", "iphone 16e", [])
    assert not compare.relevant("Apple iPhone 16 128", "iphone 16e", [])
    assert match.model_query("iPhone 16e 128gb") == "iphone 16e 128"


def _offers(titles, broken_at=None):
    for n, title in enumerate(titles):
        if n == broken_at:
            raise RuntimeError("страница не открылась")
        yield Listing(source="olx", ext_id=str(n), title=title, url=f"https://olx.uz/{n}", price=7_000_000 + n, currency="UZS")


def _run(monkeypatch, titles, broken_at=None):
    used = []

    def fetch(*args, **kwargs):
        for item in _offers(titles, broken_at):
            used.append(item)
            yield item

    class Stub:
        def __getattr__(self, name):
            return lambda *a, **k: {}

        @property
        def conn(self):
            return SimpleNamespace(execute=lambda *a: SimpleNamespace(fetchall=list))

    class Fx(Stub):
        def to_rub(self, price, currency):
            return price / 150

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(compare, "listing_dict", lambda row: row)
    cfg = SimpleNamespace(http={}, econ={}, routes=[], avito_channel="relay", proxies=[])
    out = compare.run(cfg, Stub(), Fx(), Stub(), Stub(), "iphone 16", ["olx"])
    return out["markets"][0], len(used)


def test_looks_deeper_until_enough(monkeypatch):
    titles = ["iPhone 16 Pro Max" if n % 5 else f"iPhone 16 128 n{n}" for n in range(400)]
    row, used = _run(monkeypatch, titles)
    assert row["count"] == compare.SHOW
    assert 150 < used < 400


def test_stops_after_first_page_when_enough(monkeypatch):
    assert _run(monkeypatch, [f"iPhone 16 128 n{n}" for n in range(400)])[1] == compare.ENOUGH


def test_failed_next_page_keeps_found(monkeypatch):
    row, _ = _run(monkeypatch, [f"iPhone 16 128 n{n}" for n in range(400)], broken_at=30)
    assert row["count"] == 30
    assert not row["error"]
