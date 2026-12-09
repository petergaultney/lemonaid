"""Which inbox rows are bookmarks, and the channel a bookmarked terminal gets.

A bookmark's channel is derived from the terminal it names, so marking the same
pane twice renames its bookmark rather than adding a second one.
"""

import hashlib
import typing as ty
from collections import abc

PREFIX: ty.Final = "mark:"


def is_bookmark(channel: str) -> bool:
    return channel.startswith(PREFIX)


def channel_for(switch_source: str, metadata: abc.Mapping[str, ty.Any]) -> str:
    """The channel for a terminal: tmux's (socket, pane, server start), or cmux's surface."""
    if switch_source == "tmux":
        identity = metadata["tmux_pane_identity"]
        parts = [metadata.get("tmux_socket") or "", identity[0], str(identity[1])]
    else:
        parts = [metadata["cmux_surface"]]
    digest = hashlib.sha256("\0".join([switch_source, *parts]).encode()).hexdigest()
    return f"{PREFIX}{digest[:12]}"
