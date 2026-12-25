"""The grove's palette: the inbox's status colors, plus leaves, bark and ground."""

from ... import config, status_registry
from ...brief import colors
from ...inbox import context_color, provider_color
from ..kinds.citrus import CITRUS
from ..model import Lemon
from .canvas import BACKGROUND, mix

ALERT = colors.ALERT_COLOR  # warnings that aren't a lemon's status
WARN = colors.ATTENTION_COLOR
TEXT = "#e6ebf2"
MUTED = "#7c8696"
IDLE = "#8b949e"
BRANCH = "#c678dd"  # the inbox draws branches in the terminal's magenta; the canvas needs a hex
TAG = "#4a5260"
PULSE_DEPTH = 0.45
LEMON = "#f2d94e"
GOLD = "#e0b84c"  # an ornament's cap
TRUNK, TRUNK_SHADE = CITRUS.bark
BAR = "#161b24"


def status_text(status: str) -> str:
    """A status word's color on a plain dark background."""
    return colors.status_text_style(status).removeprefix("bold ") or TEXT


def fill(status: str) -> str:
    """A status's fill color; "" for a word that isn't a configured status."""
    found = status_registry.by_name(config.brief_statuses()).get(status)
    return found.fill if found else ""


def on_status(status: str) -> str:
    found = status_registry.by_name(config.brief_statuses()).get(status)
    return found.on_fill if found else "#ffffff"


def tree_status(lemons: tuple[Lemon, ...]) -> str:
    """The most urgent status among *lemons*, in the inbox's order; "" when none has one."""
    present = {lemon.status for lemon in lemons}
    return next((s.name for s in config.brief_statuses() if s.name in present), "")


def lemon_color(lemon: Lemon, phase: float) -> str:
    """A lemon's dot: its status's text color, which shows on a crown where its fill wouldn't,
    grey when it has none, pulsing toward the background mid-turn.
    """
    base = status_text(lemon.status) if fill(lemon.status) else IDLE
    if lemon.quiet:
        base = mix(base, BACKGROUND, 0.4)
    return mix(base, BACKGROUND, PULSE_DEPTH * phase) if lemon.working else base


def reading_color(context: str) -> str:
    """A context reading's color, as the inbox colors it; *context* is like "42%"."""
    if not context.rstrip("%").isdigit():
        return IDLE

    return context_color.color(int(context.rstrip("%"))).triplet.hex


def lemon_glyph(lemon: Lemon, glyphs: tuple[str, str] = ("●", "∘")) -> str:
    """*glyphs* are a lemon's and a `done` lemon's."""
    if lemon.jump_problem:
        return "x"

    return glyphs[lemon.status == "done"]


def model_color(lemon: Lemon) -> str:
    """A lemon's model label color, as the inbox colors it by provider."""
    return provider_color.color(lemon.channel, lemon.provider) or MUTED


DARK_INK, LIGHT_INK = "#0b0e13", "#f5f7fa"
_DARK_LUMINANCE, _LIGHT_LUMINANCE = 0.0043, 0.928  # their WCAG relative luminance


def ink_on(color: str) -> str:
    """Dark or light text, whichever reads better on the `#rrggbb` *color*."""
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    light = tuple(
        ((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92
        for c in (red, green, blue)
    )
    luminance = 0.2126 * light[0] + 0.7152 * light[1] + 0.0722 * light[2]
    dark_contrast = (luminance + 0.05) / (_DARK_LUMINANCE + 0.05)
    light_contrast = (_LIGHT_LUMINANCE + 0.05) / (luminance + 0.05)
    return DARK_INK if dark_contrast > light_contrast else LIGHT_INK
