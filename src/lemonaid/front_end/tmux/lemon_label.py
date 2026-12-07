"""A lemon's tab label, from the `[tmux-window] lemon_label` template.

The config refuses a template that could fail to format (`lemon_label_problem`); `render`
still falls back on one that does, so a gap in that check can't stop the label client.
"""

import string
import typing as ty
import unicodedata

from ...inbox.model_label import model_label
from ...window_status import get_color
from .pane_lemons import Lemon


class _TmuxText(string.Formatter):
    """Formats each field, then doubles its `#` so tmux draws it instead of reading a style,
    and turns each control character into a space so a line break can't split the tmux
    command that sets the label.

    Doubling after the format spec means `{slug:.15}` can't cut a `##` in half.
    """

    def format_field(self, value: ty.Any, format_spec: str) -> str:
        text = super().format_field(value, format_spec).replace("#", "##")
        return "".join(" " if unicodedata.category(c) == "Cc" else c for c in text)


def render(template: str, lemon: Lemon, harness: str) -> str | None:
    """*template* filled from *lemon* and *harness*, or None when that is blank or fails."""
    short = model_label(lemon.model)
    fields = {
        "name": lemon.name,
        "slug": lemon.slug,
        "model": lemon.model,
        "model_short": short[0] if short else "",
        "emoji": lemon.emoji,
        "harness": harness,
    }
    try:
        text = _TmuxText().format(template, **fields)
    except (ValueError, LookupError, AttributeError):  # LookupError: an unknown field
        return None
    return text if text.strip() else None


def label(template: str, lemon: Lemon, harness: str) -> str | None:
    """`render` in the color of the lemon's name, as a whole tab label."""
    text = render(template, lemon, harness)
    return f"#[fg={get_color(lemon.name)}]{text}#[fg=default]" if text else None
