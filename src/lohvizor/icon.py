"""Значок программы: рисуем сами, чтобы не хранить бинарники."""
from __future__ import annotations

import struct
import zlib
from functools import lru_cache
from math import hypot

INK, RED, WHITE = (21, 20, 12), (221, 44, 26), (255, 255, 255)
# бирка: прямоугольник со срезанными верхними углами и ниткой. Стороны заданы нормалью и отступом от центра
SIDES = ((0.0, 1.0, 0.29), (0.0, -1.0, 0.29), (1.0, 0.0, 0.20), (-1.0, 0.0, 0.20), (0.707, -0.707, 0.272), (-0.707, -0.707, 0.272))


@lru_cache(maxsize=4)
def png(size: int = 512) -> bytes:
    """Красная бирка с прищуренным глазом на жёлтом."""
    half, corner = 0.4023, 0.181  # размеры значка из шаблона Apple: другой размер система вкладывает в чёрную рамку
    rows = bytearray()
    for py in range(size):
        rows.append(0)
        y = (py + 0.5) / size - 0.5
        # ровный жёлтый macOS в тёмном режиме меняет на чёрный, переход цвета не трогает
        ground: tuple[int, ...] = (255, round(228 - 50 * (y + 0.5)), 10)
        for px in range(size):
            x = (px + 0.5) / size - 0.5
            back = hypot(max(abs(x) - half + corner, 0), max(abs(y) - half + corner, 0)) - corner
            if back * size > 0.5:
                rows += b"\0\0\0\0"
                continue
            body = max(a * x + b * y - c for a, b, c in SIDES)
            thread = max(abs(x) - 0.008, abs(y + 0.33) - 0.10)
            hole, eye, pupil = hypot(x, y + 0.205) - 0.026, hypot(x, y - 0.04) - 0.135, hypot(x, y - 0.065) - 0.06
            lid = max(abs(x) - 0.145, abs(y + 0.012) - 0.0125)
            color = ground
            for edge, paint in ((body, RED), (hole, INK), (thread, INK), (max(eye, -0.012 - y), WHITE), (max(pupil, -0.012 - y), INK), (lid, INK)):
                part = min(max(0.5 - edge * size, 0.0), 1.0)  # край сглажен
                if part:
                    color = tuple(round(o + (n - o) * part) for o, n in zip(color, paint, strict=True))
            rows += bytes(color) + bytes([round(255 * min(max(0.5 - back * size, 0.0), 1.0))])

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
