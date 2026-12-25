"""Christmas trees: conifers whose lemons hang as ornaments."""

from ..draw.canvas import mix
from .kind import Fruit, Kind

_ORNAMENTS = Fruit(
    glyphs=(("●", "∘"), ("◆", "◇")),
    sprites=(
        ("..g..", ".hff.", "hfffs", ".fss."),
        ("..g..", ".hff.", "hffff", "ffffs", ".sss."),
        ("..g..", "..h..", ".hff.", "hffss", ".fss.", "..s.."),  # a drop, pointed at both ends
        ("..gg..", ".hfff.", "hhffff", "ffffss", "fffsss", ".ssss."),
    ),
    cap="╷",
)


def _conifer(
    name: str,
    leaf: tuple[str, str, str, str],
    bark: tuple[str, str],
    outline: tuple[tuple[float, float], ...],
    boughs: bool = True,
) -> Kind:
    darkest, dark, light, lightest = (mix(shade, "#d8f0a0", 0.14) for shade in leaf)
    return Kind(name, leaf, (darkest, dark, light, lightest), bark, _ORNAMENTS, outline, boughs)


def _tiers(
    count: int, foot: float, tuck: float, shelf: float = 0
) -> tuple[tuple[float, float], ...]:
    """An outline of *count* tiers, each longer and wider than the one above, to *foot* across at
    the bottom. Each starts at *tuck* of the width above it, and runs level for its last *shelf*.
    """
    ends = [(i / count) ** 1.15 for i in range(count + 1)]
    wides = [0.04, *(foot * (0.12 + 0.88 * i / count) for i in range(1, count + 1))]
    return tuple(
        point
        for i in range(count)
        for point in dict.fromkeys(
            (
                (ends[i], wides[i] * (tuck if i else 1)),
                (ends[i + 1] - shelf * (ends[i + 1] - ends[i]), wides[i + 1]),
                (ends[i + 1], wides[i + 1]),
            )
        )
    )


FIR = _conifer(
    "fir",
    ("#1d4631", "#2b6240", "#3f804f", "#66a86c"),
    ("#7d5a3a", "#4f3724"),
    _tiers(6, 0.64, 0.66),
)
SPRUCE = _conifer(  # a smooth blue cone with a notched edge
    "spruce",
    ("#24454e", "#35636c", "#4f8289", "#83b1b3"),
    ("#75604c", "#483a2e"),
    (
        (0, 0.02),
        (0.24, 0.24),
        (0.24, 0.14),
        (0.45, 0.36),
        (0.45, 0.24),
        (0.66, 0.48),
        (0.66, 0.34),
        (0.85, 0.6),
        (0.85, 0.44),
        (1, 0.62),
    ),
    boughs=False,
)
PINE = _conifer(  # bushy, its tiers rounded, on red bark
    "pine",
    ("#38502a", "#526f33", "#729145", "#9dba62"),
    ("#a5653c", "#6b3e25"),
    (
        (0, 0.04),
        (0.1, 0.16),
        (0.2, 0.23),
        (0.24, 0.18),
        (0.4, 0.38),
        (0.44, 0.3),
        (0.6, 0.52),
        (0.65, 0.43),
        (0.82, 0.63),
        (0.86, 0.54),
        (0.96, 0.64),
        (1, 0.56),
    ),
)
CYPRESS = _conifer(  # a slim flame with no tiers
    "cypress",
    ("#2f5a2c", "#457c37", "#619d47", "#91c565"),
    ("#80603f", "#503a27"),
    ((0, 0.03), (0.2, 0.22), (0.5, 0.38), (0.8, 0.44), (0.93, 0.38), (1, 0.26)),
)
CEDAR = _conifer(  # level shelves with deep gaps between them
    "cedar",
    ("#2b493c", "#406650", "#5b8567", "#8aae88"),
    ("#8c5744", "#5b352a"),
    _tiers(5, 0.72, 0.42, shelf=0.4),
)

ALL = (FIR, SPRUCE, PINE, CYPRESS, CEDAR)
