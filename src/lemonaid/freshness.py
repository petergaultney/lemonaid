"""How recently an unread lemon spoke, as one color the stand, the grove and the inbox share.

An unread lemon's color runs from lime, as it speaks, down through green, teal and blue toward
deep sea blue: halfway there after one half-life, three quarters after two, and so on, so it slows
as it goes rather than stopping at a cutoff. A read lemon is deep sea at once.
"""

RAMP = ("#d8f25a", "#5fd38a", "#22a6b3", "#2f6fb8", "#2b4170")
HALF_LIFE = 2 * 60 * 60  # seconds, as `[tui] unread_half_life_hours` defaults
# The colors the ramp holds: a list redraws when an age crosses one, not every second. An unread
# lemon stops one step short of deep sea, so it never looks read.
_STEPS = 16
_DARK_INK, _LIGHT_INK = "#0b0e13", "#e6ebf2"


def _mix(a: str, b: str, t: float) -> str:
    channels = (
        round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t) for i in (1, 3, 5)
    )
    return "#" + "".join(f"{c:02x}" for c in channels)


def color(age: float, unread: bool, half_life: float = HALF_LIFE) -> str:
    """*age* and *half_life* are in seconds; *age* is since the lemon last spoke."""
    if not unread:
        return RAMP[-1]

    faded = 1 - 0.5 ** (max(0.0, age) / max(1.0, half_life))
    at = min(_STEPS - 1, int(faded * _STEPS)) / _STEPS * (len(RAMP) - 1)
    i = min(len(RAMP) - 2, int(at))
    return _mix(RAMP[i], RAMP[i + 1], at - i)


def ink(fill: str) -> str:
    """Dark text on the ramp's light half, light text on its dark half."""
    red, green, blue = (int(fill[i : i + 2], 16) for i in (1, 3, 5))
    return _DARK_INK if 0.299 * red + 0.587 * green + 0.114 * blue > 120 else _LIGHT_INK
