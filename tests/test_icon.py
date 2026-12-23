"""Значок программы собирается из контуров логотипа и годится для macOS и Windows."""
import io
import struct

from PIL import Image

from lohvizor import icon


def test_icon_files():
    data = icon.icns()
    assert data[:4] == b"icns" and struct.unpack(">I", data[4:8])[0] == len(data)
    assert Image.open(io.BytesIO(icon.ico())).ico.sizes() == {(16, 16), (32, 32), (48, 48), (256, 256)}


def test_icon_picture():
    big = Image.open(io.BytesIO(icon.png(256)))
    assert big.getpixel((0, 0))[3] == 0  # углы прозрачные
    assert big.getpixel((128, 40))[:2][0] == 255 and big.getpixel((128, 40))[2] == 10  # жёлтая плитка
    dark = sum(sum(p[:3]) < 90 and p[3] == 255 for p in big.getdata())
    assert 0.1 < dark / 256 ** 2 < 0.3  # знак на месте
