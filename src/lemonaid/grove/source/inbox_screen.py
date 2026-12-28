"""The grove screen as the inbox opens it, drawn from what the inbox last read."""

import functools
from collections import abc

from ... import grove_name
from ...config import Config
from ...inbox.tui.live import inbox_frame
from ...inbox.tui.views.usage_screen import UsageScreen
from ...remote_groves import terminal
from ..layout import view
from ..tui import flip
from ..tui.frame import Grove
from ..tui.screen import GroveScreen, Overlay
from . import edits, live


def for_inbox(
    latest_frame: abc.Callable[[], inbox_frame.Frame | None],
    config: Config,
    rename_session: abc.Callable[[str, str], str] | None = None,
    grove: Grove | None = None,
    block: str = "",
) -> GroveScreen:
    """*rename_session(old, new)* renames a tmux session, for renaming a tree from the grove.
    The screen shows *grove*, else one loaded here without lemon cards, until its first refresh
    in a worker brings them, zoomed into the block numbered *block* if there is one.
    """
    return GroveScreen(
        live.from_inbox(latest_frame, config),
        edit=functools.partial(edits.ask, config=config, rename_session=rename_session),
        pan=view.load(),
        keep_pan=view.save,
        nudge=(config.tui.grove_pan_columns, config.tui.grove_pan_rows),
        big_trees=config.tui.grove_big_trees,
        pulse_seconds=config.tui.grove_pulse_seconds,
        flips=flip.configured(config),
        select_key=config.tui.grove_select_key,
        named=grove_name.current,
        others=terminal.elsewhere(),
        grove=grove or live.from_inbox(latest_frame, config, cards=False)(),
        block=block,
        overlays={
            config.tui.keybindings.usage_view: Overlay(
                "usage for each limit window", lambda: UsageScreen(config)
            )
        },
    )
