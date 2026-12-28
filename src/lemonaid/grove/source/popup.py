"""The grove in a fast tmux popup, running in its hidden session between popups."""

import functools
import subprocess
from collections import abc

from ... import go, grove_name
from ...config import load_config
from ...inbox import db, watcher_service
from ...inbox.tui.views.usage_screen import UsageScreen
from ...lemon_watchers.common import detect_terminal_switch_source
from ...remote_groves import terminal
from ..layout import view
from ..tui import flip
from ..tui.app import GroveApp
from ..tui.screen import Overlay
from . import edits, live


def _switch_source() -> str | None:
    source = detect_terminal_switch_source()
    return None if source == "unknown" else source


def _choose(channel: str, client: str) -> str:
    with db.connect() as conn:
        found = db.get_by_channel(conn, channel, unread_only=False)
    if found is None:
        return f"No live lemon on {channel}"

    try:
        go.jump_tmux(found, client)
    except (LookupError, ValueError, OSError, subprocess.SubprocessError) as error:
        return f"Could not switch to {found.name or channel}: {error}"
    return ""


def run(
    opener: abc.Callable[[], str],
    rename_session: abc.Callable[[str, str], str],
    hide: abc.Callable[[], None],
    take_zoom: abc.Callable[[], str],
) -> None:
    """Show the grove until its session ends, switching the client that last opened the popup
    to the lemon chosen and hiding the popup after each choice. Each time it is shown, it zooms
    into the block *take_zoom()* names, if any.
    """
    config = load_config()
    GroveApp(
        watcher_service.ensuring(lambda: live.fresh(config, _switch_source())),
        refresh_every=3.0,
        edit=functools.partial(edits.ask, config=config, rename_session=rename_session),
        choose=lambda channel: _choose(channel, opener()),
        leave=hide,
        pan=view.load,
        keep_pan=view.save,
        nudge=(config.tui.grove_pan_columns, config.tui.grove_pan_rows),
        big_trees=config.tui.grove_big_trees,
        pulse_seconds=config.tui.grove_pulse_seconds,
        flips=flip.configured(config),
        select_key=config.tui.grove_select_key,
        named=grove_name.current,
        others=terminal.elsewhere(),
        zoom_to=take_zoom,
        start_held=True,
        overlays={
            config.tui.keybindings.usage_view: Overlay(
                "usage for each limit window", lambda: UsageScreen(config)
            )
        },
    ).run()
