"""What a lemon page's status line says about its lemon, after Claude Code's status line.

`status_line.js` draws it, and adds the times it reads off the conversation.
"""

import math
import os

from ..config import Config
from ..grove.source import blocks
from ..harness.claude import statusline
from ..inbox import context_color, db, model_label, provider_color


def _asked(row: db.Notification) -> float:
    """When the lemon's user last sent it a message, in epoch seconds, or 0 where nothing
    recorded it."""
    sent = (
        statusline.last_message_time(statusline.get_session_timestamp_file(row.metadata))
        if row.channel.startswith("claude:")
        else row.metadata.get("turn_started_at")
    )
    return sent if isinstance(sent, int | float) and 0 < sent < math.inf else 0


def _context(row: db.Notification, config: Config) -> dict:
    """The reading the grove shows, in its color; without a threshold, the share of the window,
    as Claude Code's status line shows it."""
    used, window = row.metadata.get("context_tokens"), row.metadata.get("context_window")
    if not isinstance(used, int) or used <= 0:
        return {"context": "", "context_color": "", "context_detail": ""}

    sized = isinstance(window, int) and window > 0
    reading = blocks.context_reading(row, config.tui.context_threshold)
    return {
        "context": reading or (f"{used * 100 // window}%" if sized else ""),
        "context_color": context_color.color(int(reading[:-1])).triplet.hex if reading else "",
        "context_detail": f"{used:,} of {window:,} tokens" if sized else f"{used:,} tokens",
    }


def of(row: db.Notification, config: Config) -> dict:
    cwd = str(row.metadata.get("cwd") or "")
    label = model_label.model_label(row.metadata.get("model"))
    return {
        "cwd": cwd,
        "place": os.path.basename(cwd.rstrip("/")),
        "branch": str(row.metadata.get("git_branch") or ""),
        "model": label[0] if label else "",
        "model_color": provider_color.color(row.channel, label[1]) if label else "",
        "asked": _asked(row),
        **_context(row, config),
    }
