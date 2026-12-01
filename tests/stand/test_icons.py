"""A grove's icons in its own color: the lemon's yellows change, everything else stays."""

import struct
import zlib

import pytest

from lemonaid.stand import icons


def _png(pixels: list[list[tuple[int, int, int]]], filter_kind: int) -> bytes:
    """An RGB PNG whose rows each use *filter_kind*: 0 none, 2 up."""
    width = len(pixels[0])
    rows, prior = [], bytes(width * 3)
    for row in pixels:
        flat = bytes(c for pixel in row for c in pixel)
        sent = (
            flat
            if filter_kind == 0
            else bytes((a - b) & 0xFF for a, b in zip(flat, prior, strict=True))
        )
        rows.append(bytes([filter_kind]) + sent)
        prior = flat

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, len(pixels), 8, 2, 0, 0, 0)
    return b"".join(
        [
            b"\x89PNG\r\n\x1a\n",
            chunk(b"IHDR", header),
            chunk(b"IDAT", zlib.compress(b"".join(rows))),
            chunk(b"IEND", b""),
        ]
    )


def _pixels(content: bytes) -> list[tuple[int, int, int]]:
    width, height = struct.unpack(">II", content[16:24])
    raw = zlib.decompress(content[content.index(b"IDAT") + 4 : content.index(b"IEND") - 8])
    rows = [raw[y * (width * 3 + 1) + 1 : (y + 1) * (width * 3 + 1)] for y in range(height)]
    return [tuple(row[i : i + 3]) for row in rows for i in range(0, len(row), 3)]


YELLOW, RED, WHITE = (249, 200, 14), (224, 48, 47), (255, 255, 255)


@pytest.mark.parametrize("filter_kind", [0, 2])
def test_only_the_yellows_take_the_color(filter_kind):
    recolored = _pixels(icons.png(_png([[YELLOW, RED], [WHITE, YELLOW]], filter_kind), (0, 0, 255)))

    blue = recolored[0]
    assert blue[2] > blue[0] and blue[2] > blue[1]
    assert recolored[1:3] == [RED, WHITE]
    assert recolored[3] == blue


def test_an_svg_recolors_its_yellows_and_keeps_its_straw():
    text = '<stop stop-color="#f9c80e"/><rect fill="#e0302f"/>'

    recolored = icons.svg(text, (0, 0, 255))

    assert "#f9c80e" not in recolored and 'fill="#e0302f"' in recolored


def test_a_color_is_hex():
    assert icons.hex_rgb("#3a7bd5") == (0x3A, 0x7B, 0xD5)
    assert icons.hex_rgb("#fff") == (255, 255, 255)
    with pytest.raises(ValueError):
        icons.hex_rgb("blue")
