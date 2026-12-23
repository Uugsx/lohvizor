from __future__ import annotations

from lohvizor.sources import avito


def test_biggest_photo_is_taken():
    item = avito._item_from_api({"id": 1, "title": "iPhone 13", "url": "/moskva/telefony/iphone_13_1",
                                 "images": [{"208x156": "s.jpg", "640x480": "l.jpg", "416x312": "m.jpg"},
                                            {"236x236": "only.jpg"}]})
    assert item.images == ["l.jpg", "only.jpg"]


def test_item_without_id_keeps_own_identity():
    """Без id объявления не склеиваются в одно: id берётся из ссылки."""
    a = avito._item_from_api({"title": "iPhone 13", "urlPath": "/moskva/telefony/iphone_13_3456789"})
    b = avito._item_from_api({"title": "iPhone 14", "urlPath": "/moskva/telefony/iphone_14_no_number"})
    c = avito._item_from_api({"title": "Реклама"})
    assert a.ext_id == "3456789"
    assert b.ext_id not in ("", "None", a.ext_id)
    assert c is None
    assert avito._item_from_api({"id": 0, "title": "x", "url": "/a_5"}).ext_id == "0"
