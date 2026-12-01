"""A grove's icons in its own color (`stand serve --color`), so a phone with two groves installed
tells the apps apart. The lemon's yellows take the color's hue and saturation; its shading, the
white pith and the red straw stay as they are.
"""

import colorsys
import functools
import re
import struct
import zlib
from collections import abc

_YELLOWS = (25 / 360, 70 / 360)  # the hues the lemon's rind, pulp and shading span
_GRAYISH = 0.08  # saturation below which a pixel is the pith or a white, not the lemon


def hex_rgb(color: str) -> tuple[int, int, int]:
    """*color* as `#rrggbb` or `#rgb`; ValueError otherwise."""
    found = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", color.strip())
    if not found:
        raise ValueError(f"{color!r} is not a color like #3a7bd5")

    digits = found.group(1)
    digits = "".join(c * 2 for c in digits) if len(digits) == 3 else digits
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


@functools.lru_cache(maxsize=65536)
def _pixel(rgb: tuple[int, int, int], hue: float, saturation: float) -> tuple[int, int, int]:
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    if s < _GRAYISH or not _YELLOWS[0] <= h <= _YELLOWS[1]:
        return rgb

    r, g, b = colorsys.hsv_to_rgb(hue, s * saturation, v)
    return round(r * 255), round(g * 255), round(b * 255)


def _shade(color: tuple[int, int, int]) -> tuple[float, float]:
    """The hue and the saturation, as a fraction of full, that the yellows take from *color*."""
    h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
    return h, s


def svg(text: str, color: tuple[int, int, int]) -> str:
    hue, saturation = _shade(color)

    def each(found: re.Match) -> str:
        r, g, b = _pixel(hex_rgb(found.group(0)), hue, saturation)
        return f"#{r:02x}{g:02x}{b:02x}"

    return re.sub(r"#[0-9a-fA-F]{6}\b", each, text)


def _chunks(content: bytes) -> abc.Iterator[tuple[bytes, bytes]]:
    at = 8
    while at < len(content):
        (length,) = struct.unpack(">I", content[at : at + 4])
        yield content[at + 4 : at + 8], content[at + 8 : at + 8 + length]
        at += 12 + length


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def _unfiltered(raw: bytes, width: int, depth: int, height: int) -> abc.Iterator[bytearray]:
    """Each row's pixels, the PNG row filters undone."""
    stride, prior = width * depth, bytearray(width * depth)
    for y in range(height):
        start = y * (stride + 1)
        kind, row = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            left = row[i - depth] if i >= depth else 0
            up = prior[i]
            corner = prior[i - depth] if i >= depth else 0
            row[i] = (
                row[i] + (0, left, up, (left + up) // 2, _paeth(left, up, corner))[kind]
            ) & 0xFF
        yield row
        prior = row


def png(content: bytes, color: tuple[int, int, int]) -> bytes:
    """*content*, an 8-bit RGB or RGBA PNG without interlacing, recolored."""
    chunks = list(_chunks(content))
    width, height, bits, kind, _, _, interlaced = struct.unpack(">IIBBBBB", chunks[0][1])
    if bits != 8 or kind not in (2, 6) or interlaced:
        raise ValueError("only 8-bit RGB or RGBA PNGs without interlacing are recolored")

    depth, (hue, saturation) = 3 if kind == 2 else 4, _shade(color)
    raw = zlib.decompress(b"".join(data for name, data in chunks if name == b"IDAT"))
    rows = []
    # Each row is recolored in a copy, since the next row's filter reads the original.
    for row in map(bytearray, _unfiltered(raw, width, depth, height)):
        for i in range(0, len(row), depth):
            row[i : i + 3] = bytes(_pixel(tuple(row[i : i + 3]), hue, saturation))
        rows.append(b"\x00" + row)
    return b"".join(
        [
            content[:8],
            _chunk(b"IHDR", chunks[0][1]),
            _chunk(b"IDAT", zlib.compress(b"".join(rows), 9)),
            _chunk(b"IEND", b""),
        ]
    )
