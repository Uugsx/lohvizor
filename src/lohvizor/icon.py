"""Значок программы: «(h)» с мамонтом на жёлтом. Рисуем сами из контуров, чтобы не хранить бинарники."""
from __future__ import annotations

import re
import struct
import zlib
from functools import lru_cache
from math import hypot

INK = (13, 13, 13)
# контуры логотипа, команды M L H V C Z с абсолютными координатами. Те же кривые в web/index.html и docs/logo.svg
LEFT = "M517.3 113.8H550.7C531 147 520.8 183 520.8 220.2C520.8 257.5 531 293.5 550.7 326.7H517.3C497.5 293.5 487.3 257.5 487.3 220.2C487.3 183 497.5 147 517.3 113.8Z"
RIGHT = "M750.1 113.8H716.7C736.4 147 746.6 183 746.6 220.2C746.6 257.5 736.4 293.5 716.7 326.7H750.1C769.9 293.5 780.1 257.5 780.1 220.2C780.1 183 769.9 147 750.1 113.8Z"
_BACK = ("M575.8 139C575.8 126.5 582 120 594.5 120H608C620.5 120 626.4 126.5 626.4 139V186.9C636 178 649 173.1 664 173.1"
         "C694 173.1 710.6 193 710.6 226V315.4H661V236.6L655.7 250L649.6 232.6L644.2 247.5L638 232.4L632.3 247.3L626.4 235.5V315.4H575.8")
_FACE = "V233.5C597 235 611.5 221 611.7 198L594.2 192.9C594 202 588 208 575.8 210.8Z"
TUSK = "M543.5 191.8C541 212 553 231 575.8 233.5V211C561 213 550 205 543.5 191.8Z"
_TOES = ("V297.1H588.3C591.8 297.1 591.8 291.8 588.3 291.8H575.8V281.1H591.7C595.4 281.1 595.4 275.6 591.7 275.6H575.8"
         "V265H595.3C599 265 599 259.5 595.3 259.5H575.8")
EYE = ("M590.2 158.2C590.2 152.3 595 147.5 601 147.5C607 147.5 611.9 152.3 611.9 158.2C611.9 161.9 606.1 161.9 606.1 158.2"
       "C606.1 155.3 603.9 153.1 601 153.1C598.2 153.1 596 155.3 596 158.2C596 161.9 590.2 161.9 590.2 158.2Z")
FULL = (LEFT, RIGHT, TUSK, _BACK + _TOES + _FACE, EYE)
SMALL = (TUSK, _BACK + _FACE)  # до 64 точек скобки, глаз и пальцы слипаются в кашу


def _lines(path: str) -> list[list[tuple[float, float]]]:
    """Контур отрезками: кривые Безье делим на равные куски."""
    out: list[list[tuple[float, float]]] = []
    x = y = 0.0
    for name, rest in re.findall(r"([MLHVCZ])([^MLHVCZ]*)", path):
        n = [float(v) for v in rest.split()]
        if name == "C":
            for i in range(1, 25):
                t, u = i / 24, 1 - i / 24
                k = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
                out[-1].append((k[0] * x + k[1] * n[0] + k[2] * n[2] + k[3] * n[4], k[0] * y + k[1] * n[1] + k[2] * n[3] + k[3] * n[5]))
        if name == "Z":
            continue
        x, y = (n[-2], n[-1]) if name in "MLC" else (n[0], y) if name == "H" else (x, n[0])
        if name == "M":
            out.append([])
        if name != "C":
            out[-1].append((x, y))
    return out


Loops = list[list[tuple[float, float]]]


def _tile() -> Loops:
    """На плитке скобки выше и стоят дальше от мамонта, чем в слове."""
    out = [loop for path in FULL[2:] for loop in _lines(path)]
    for path, was, now in ((LEFT, 487.3, 472.2), (RIGHT, 716.7, 727.0)):
        out += [[(now + (x - was) * 1.043, 104.6 + (y - 113.8) * 1.0625) for x, y in loop] for loop in _lines(path)]
    return out


def _cover(shape: Loops, size: int, scale: float, dx: float, dy: float) -> list[list[float]]:
    """Доля закрашенного в каждой точке: четыре строки на точку, по горизонтали считаем точно."""
    grid = [[0.0] * size for _ in range(size)]
    loops = [[(px * scale + dx, py * scale + dy) for px, py in loop] for loop in shape]
    for row in range(size * 4):
        y, hits = (row + 0.5) / 4, []
        for loop in loops:
            for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1], strict=True):
                if (y0 <= y) != (y1 <= y):
                    hits.append(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
        hits.sort()
        line = grid[row // 4]
        for a, b in zip(hits[::2], hits[1::2], strict=True):
            for px in range(max(int(a), 0), min(int(b) + 1, size)):
                line[px] += (min(b, px + 1) - max(a, px)) / 4
    return grid


@lru_cache(maxsize=8)
def png(size: int = 512) -> bytes:
    half, corner = (0.4023, 0.181) if size > 64 else (0.46, 0.13)  # крупный по шаблону Apple: иначе система вложит его в чёрную рамку
    shape, middle, width = (_tile(), 632.7, 321.0) if size > 64 else ([loop for path in SMALL for loop in _lines(path)], 626.9, 167.4)
    scale = size * half * 2 * (0.86 if size > 64 else 0.631) / width
    ink = _cover(shape, size, scale, size / 2 - middle * scale, size / 2 - 217.7 * scale)
    rows = bytearray()
    for py in range(size):
        rows.append(0)
        y = (py + 0.5) / size - 0.5
        # ровный жёлтый macOS в тёмном режиме меняет на чёрный, переход цвета не трогает
        ground = (255, round(214 - 12 * (y + 0.5)), 10)
        for px in range(size):
            x = (px + 0.5) / size - 0.5
            back = hypot(max(abs(x) - half + corner, 0), max(abs(y) - half + corner, 0)) - corner
            part = min(ink[py][px], 1.0)
            rows += bytes(round(o + (n - o) * part) for o, n in zip(ground, INK, strict=True))
            rows.append(round(255 * min(max(0.5 - back * size, 0.0), 1.0)))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def icns() -> bytes:
    kinds = ((b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic08", 256), (b"ic09", 512))
    body = b"".join(kind + struct.pack(">I", len(png(size)) + 8) + png(size) for kind, size in kinds)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def ico() -> bytes:
    sizes = (16, 32, 48, 256)
    head, body, at = struct.pack("<HHH", 0, 1, len(sizes)), b"", 6 + 16 * len(sizes)
    for size in sizes:
        data = png(size)
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    return head + body
