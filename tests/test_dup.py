"""Копии одного лота по фотографиям: перезалив, второй аккаунт, другая цена."""
from lohvizor import compare, dup, sources
from lohvizor.db import Db
from lohvizor.models import Listing

from .test_smoke import StubFx, make_cfg

PHOTO = "https://cdn.olx.uz/img/8f3a1c2e/iphone13-1.jpg"


def lot(ext_id, price, images=(), seller="7", title="iPhone 13 128GB"):
    return Listing(source="olx", ext_id=str(ext_id), title=title, url=f"https://olx.uz/{ext_id}",
                   price=price, currency="UZS", city="Ташкент", seller=seller, images=list(images))


def test_preset_and_query_do_not_change_key():
    again = "https://cdn2.olx.uz/img/8f3a1c2e/iphone13-1_635x635.jpg?ts=17"
    assert dup.key("iPhone 13 128GB", [PHOTO]) == dup.key("iphone 13 128 gb", [again])


def test_other_photo_is_other_item():
    assert dup.key("iPhone 13 128GB", [PHOTO]) != dup.key("iPhone 13 128GB", [PHOTO.replace("1.jpg", "2.jpg")])


def test_no_photo_has_no_key():
    assert dup.key("iPhone 13 128GB", []) == ""


def test_unique_keeps_cheapest_copy():
    cheap, dear = lot(1, 200, [PHOTO]), lot(2, 100, [PHOTO])
    assert [x.ext_id for x in dup.unique([cheap, dear])] == ["2"]


def test_unique_keeps_everything_without_photo():
    assert len(dup.unique([lot(1, 10), lot(2, 10), lot(3, 10)])) == 3


def test_pairs_marks_second_copy():
    assert [mark for _, mark in dup.pairs([lot(1, 10, [PHOTO]), lot(2, 10, [PHOTO])])] == ["", dup.key("iPhone 13 128GB", [PHOTO])]


def test_copy_from_other_seller_counted_once(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    feed = [lot(1, 3_000_000, [PHOTO], seller="7"), lot(2, 2_900_000, [PHOTO], seller="8"),
            lot(3, 3_100_000, [PHOTO.replace("1.jpg", "9.jpg")], seller="8")]
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(feed))
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "iphone 13", ["olx"])
    assert res["markets"][0]["count"] == 2


def test_photo_stored_on_write(tmp_path):
    db = Db(tmp_path / "x.db")
    db.upsert_listing(lot(1, 100, [PHOTO]).to_row(), "iphone 13 128gb", 100)
    assert db.get_listing("olx:1")["photo"] == dup.key("iPhone 13 128GB", [PHOTO])


def test_common_file_name_is_not_a_copy():
    """OLX и Wildberries называют все фото одинаково: разные снимки не должны стать одним лотом."""
    olx = "https://frankfurt.apollo.olxcdn.com:443/v1/files/{}-UZ/image;s={}"
    assert dup.key("iPhone 13", [olx.format("aaa1", "800x800")]) != dup.key("iPhone 13", [olx.format("bbb2", "800x800")])
    assert dup.key("iPhone 13", [olx.format("aaa1", "800x800")]) == dup.key("iPhone 13", [olx.format("aaa1", "200x200")])
    wb = "https://basket-25.wbbasket.ru/vol1/part1/{}/images/{}/1.webp"
    assert dup.key("Фен", [wb.format(111, "big")]) != dup.key("Фен", [wb.format(222, "big")])


def test_old_photo_marks_are_recounted(tmp_path):
    db = Db(tmp_path / "x.db")
    db.upsert_listing(lot(1, 100, [PHOTO]).to_row(), "iphone 13 128gb", 100)
    db.execute("UPDATE listings SET photo='old'")
    db.execute("PRAGMA user_version=1")
    db.conn.close()
    assert Db(tmp_path / "x.db").get_listing("olx:1")["photo"] == dup.key("iPhone 13 128GB", [PHOTO])
