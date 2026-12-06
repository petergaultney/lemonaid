"""How recently a lemon spoke, as one color the stand, the grove and the inbox share.

The color runs from lime, as it speaks, down through green, teal and blue toward deep sea blue:
halfway there after one half-life, three quarters after two, and so on, so it slows as it goes
rather than stopping at a cutoff. An unread lemon's age sits on a bubble of that color; a read
lemon's age is plain text in it, lifted by `legible` so it reads on a dark background.
"""

RAMP = ("#d8f25a", "#5fd38a", "#22a6b3", "#2f6fb8", "#2b4170")
HALF_LIFE = 2 * 60 * 60  # seconds, as `[tui] unread_half_life_hours` defaults
# The colors the ramp holds: a list redraws when an age crosses one, not every second.
_STEPS = 16
_DARK_INK, _LIGHT_INK = "#0b0e13", "#e6ebf2"
_MIN_TEXT_LUMA = 140  # of 255, the least a color may have as text on a dark background
_MAX_TEXT_LUMA = 110  # and the most it may have on a light one


def _mix(a: str, b: str, t: float) -> str:
    channels = (
        round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t) for i in (1, 3, 5)
    )
    return "#" + "".join(f"{c:02x}" for c in channels)


def color(age: float, half_life: float = HALF_LIFE) -> str:
    """*age* and *half_life* are in seconds; *age* is since the lemon last spoke."""
    faded = 1 - 0.5 ** (max(0.0, age) / max(1.0, half_life))
    at = int(faded * _STEPS) / _STEPS * (len(RAMP) - 1)
    i = min(len(RAMP) - 2, int(at))
    return _mix(RAMP[i], RAMP[i + 1], at - i)


def _luma(hex_color: str) -> float:
    red, green, blue = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.299 * red + 0.587 * green + 0.114 * blue


def ink(fill: str) -> str:
    """Dark text on the ramp's light half, light text on its dark half."""
    return _DARK_INK if _luma(fill) > 120 else _LIGHT_INK


def legible(text_color: str, light: bool = False) -> str:
    """*text_color* as text on a dark background, or on a light one if *light*: moved toward
    `_LIGHT_INK` (`_DARK_INK` if *light*) only as far as it takes to reach the luminance limit,
    so colors that already read are untouched."""
    luma = _luma(text_color)
    if light:
        if luma <= _MAX_TEXT_LUMA:
            return text_color

        return _mix(text_color, _DARK_INK, (luma - _MAX_TEXT_LUMA) / (luma - _luma(_DARK_INK)))

    if luma >= _MIN_TEXT_LUMA:
        return text_color

    return _mix(text_color, _LIGHT_INK, (_MIN_TEXT_LUMA - luma) / (_luma(_LIGHT_INK) - luma))
