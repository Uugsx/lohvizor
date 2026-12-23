"""Значок программы: рисуем сами, чтобы не хранить бинарники."""
from __future__ import annotations

import struct
import zlib

TOP, BOTTOM, INK = (255, 179, 71), (255, 138, 61), (23, 18, 10)


def png(size: int = 512) -> bytes:
    """Оранжевый квадрат со скруглением и буквой L."""
    radius, pad = size * 0.22, size * 0.06
    lo, hi = pad + radius, size - pad - radius
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        color = bytes(round(a + (b - a) * y / size) for a, b in zip(TOP, BOTTOM, strict=True)) + b"\xff"
        for x in range(size):
            dx, dy = max(lo - x, x - hi, 0), max(lo - y, y - hi, 0)
            if dx * dx + dy * dy > radius * radius:
                rows += b"\0\0\0\0"
            elif (0.34 <= x / size < 0.45 and 0.26 <= y / size < 0.74) \
                    or (0.34 <= x / size < 0.68 and 0.63 <= y / size < 0.74):
                rows += bytes(INK) + b"\xff"
            else:
                rows += color

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def icns() -> bytes:
    data = png(512)
    return b"icns" + struct.pack(">I", len(data) + 16) + b"ic09" + struct.pack(">I", len(data) + 8) + data


def ico() -> bytes:
    data = png(256)
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(data), 22) + data
