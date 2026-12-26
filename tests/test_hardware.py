"""«nvme 1tb», «rtx 4060»: деталь, а не ноутбук с ней внутри."""
import pytest

from lohvizor import compare, hardware
from lohvizor.config import Search
from lohvizor.models import Listing
from lohvizor.sources import olx


@pytest.mark.parametrize(("query", "title"), [
    ("nvme 1tb", "Samsung 980 Pro 1TB"), ("nvme 1tb", "1000 ГБ M.2 NVMe накопитель WD Black SN7100"),
    ("nvme 1tb", "SSD M.2 NVMe HIKSEMI WAVE 1TB для игрового ПК и монтажа"), ("nvme 1tb", "Kingston nv3 1tb 6000mbs new"),
    ("nvme 1tb", "WD BLACK SN850X 1TB - Бескомпромиссная скорость для ПК и PS5"), ("ssd 1tb", "Kingston NV3 NVMe 1TB"),
    ("ssd 1tb", "Внутренний твердотельный накопитель Timetec 1 ТБ 2,5 дюйма SATA III"), ("ssd 1tb", "Noutbuk uchun SSD 1TB"),
    ("rtx 4060", "Видеокарта ASUS Dual GeForce RTX 4060 EVO White OC Edition 8GB GDDR6"), ("rtx 4060", "Rtx 4060 8gb DDR6 для игрового ПК"),
    ("ddr4 16gb", "Оперативная память DDR4 16GB для ноутбука"), ("ryzen 5 5600x", "Процессор AMD Ryzen 5 5600X")])
def test_part_is_found(query, title):
    assert compare.relevant(title, query, [])


@pytest.mark.parametrize(("query", "title"), [
    ("ssd 1tb", "Моноблок HP 24 / Intel Core i3 / DDR4 8ГБ / SSD 1TB"), ("ssd 1tb", "MacBook Pro m1 13 inch 8/1tb ssd ideal xolat"),
    ("ssd 1tb", "Playstation 4 fat 1tb ssd"), ("ssd 1tb", "Игровая консоль PS5 Slim с твердотельным накопителем емкостью 1 ТБ"),
    ("nvme 1tb", "Gigabyte B650Wifi+Ryzen 7 7800X3D+32Gb+NVMe 1Tb+RTX5060"), ("nvme 1tb", "I5, 1tb nvme, 1660ti игровой компьтер"),
    ("nvme 1tb", "Samsung 870 evo SATA SSD 1TB"), ("rtx 4060", "Asus TUF F17 RTX4060"), ("rtx 4060", "HP OMEN 16 | Ryzen 7 - 7840HS | 16gb | RTX 4060"),
    ("rtx 4060", "Ryzen 7 7800x3d/ rtx 4060"), ("ddr4 16gb", "Игровой компьютер i5-12400/ RTX-4060 8Gb/ DDR4 16gb")])
def test_computer_is_not_a_part(query, title):
    assert not compare.relevant(title, query, [])


@pytest.mark.parametrize(("query", "title"), [
    ("ноутбук rtx 4060", "Ноутбук Acer Nitro RTX 4060"), ("macbook air", "MacBook Air M1 8/256 SSD"), ("playstation 5", "PlayStation 5 Slim 1TB SSD"),
    ("игровой компьютер", "Игровой компьютер i5 / RTX 3060 / SSD 1TB")])
def test_whole_computer_is_found_when_asked(query, title):
    assert hardware.asked(query) == "" and compare.relevant(title, query, [])


def test_exact_size():
    assert hardware.exact("Great Wall GW3000 1Tb", "nvme 1tb") and hardware.exact("SSD 1024GB", "ssd 1 тб")
    assert not hardware.exact("SSD 128GB / 256GB / 1TB", "ssd 1tb") and not hardware.exact("SSD 512GB", "ssd 1tb")
    assert not hardware.exact("iPhone 13 128GB", "iphone 13 128gb")


def test_cheap_real_drive_is_kept():
    def lot(title, price):
        return Listing(source="olx", ext_id=title, title=title, url="u", price=price, currency="UZS"), price
    items = [lot(f"NVMe Samsung {n} 1TB", 2600.0) for n in range(9)] + [lot("NVMe Great Wall 1Tb", 1000.0), lot("NVMe 128GB / 1TB", 260.0)]
    kept = [x.title for x, _ in compare.drop_outliers(items, lambda t: hardware.exact(t, "nvme 1tb"))]
    assert "NVMe Great Wall 1Tb" in kept and "NVMe 128GB / 1TB" not in kept


def run_olx(best, limit=400, pages=None):
    asked = []
    pages = pages or {"created_at:desc": [[1, 2], [3]], "relevance:desc": [[2, 7], [8]]}

    class Net:
        def get_json(self, url, params, headers):
            asked.append((params["sort_by"], params["offset"]))
            turn = sum(o == params["sort_by"] for o, _ in asked) - 1
            rows = pages[params["sort_by"]]
            data = [{"id": i, "url": f"u{i}", "title": f"t{i}", "params": [{"key": "price", "value": {"currency": "UZS", "value": 5}}]} for i in (rows[turn] if turn < len(rows) else [])]
            return {"data": data, "metadata": {"total_elements": 99}}
    return [x.ext_id for x in olx.fetch(Net(), Search("a", "nvme 1tb", limit=limit, best=best))], asked


def test_olx_mixes_new_and_best():
    got, asked = run_olx(True)
    assert got == ["1", "2", "7", "8", "3"]  # вперемешку и без повторов
    assert asked[:4] == [("created_at:desc", 0), ("relevance:desc", 0), ("relevance:desc", 2), ("relevance:desc", 3)]


def test_olx_watch_takes_only_new():
    got, asked = run_olx(False)
    assert got == ["1", "2", "3"] and {o for o, _ in asked} == {"created_at:desc"}
