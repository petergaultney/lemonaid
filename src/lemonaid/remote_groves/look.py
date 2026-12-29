"""Looking around a lemon on another grove: its whole block, then its grove."""

import dataclasses
import time
from collections import abc

from rich.table import Table
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.geometry import Region
from textual.screen import ModalScreen
from textual.widgets import Static

from .. import grove_name
from ..brief import status
from ..grove.draw import colors
from ..grove.tui import keys, tree_key
from ..grove.tui.frame import Grove
from ..grove.tui.screen import GroveScreen
from . import block_list, find, keep_dialog, kept, opening, snapshots
from .selections import Kind
from .snapshots import Remote

_REFRESH_SECONDS = 2.0
_KEYS = (
    "a letter, .s1, $s or # chooses a lemon, tree or block to open, pull in or follow, as do the"
    " arrows and enter · a digit another block · backspace its whole grove · esc goes back"
)


def _state(remote: Remote, now: float) -> str:
    if not remote.problem:
        return ""

    return f"offline, as it was {status.age(now - remote.heard)}: {remote.problem}"


def _named(remote: Remote) -> grove_name.GroveName:
    return grove_name.GroveName(
        remote.name + (" (offline)" if remote.problem else ""),
        remote.color,
    )


class LookScreen(ModalScreen[bool]):
    """Returns True once it has opened a lemon's page."""

    DEFAULT_CSS = """
    LookScreen { align: center middle; }
    LookScreen > VerticalScroll {
        width: 90%; max-width: 150; height: auto; max-height: 100%;
        padding: 0 1; background: #121821; border: round #f2d94e;
    }
    LookScreen Static { width: 1fr; color: #d8dee9; }
    """

    def __init__(
        self,
        found: find.Found,
        open_page: abc.Callable[[str], None],
        read: abc.Callable[[], list[Remote]] = snapshots.read,
    ) -> None:
        super().__init__()
        self._found = found
        self._open_page = open_page
        self._read = read
        self._gone = ""  # why what's shown can't be brought up to date
        self._digits = ""  # typed toward a block's number
        self._typed = tree_key.Partial()  # toward a tree's key
        self._said = ""  # what the last key or choice did

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static()

    def on_mount(self) -> None:
        self._draw()
        self.set_interval(_REFRESH_SECONDS, self._refresh_block)

    def _latest(self) -> Remote:
        id = self._found.remote.connection.id
        for remote in self._read():
            if remote.connection.id == id:
                return remote

        return dataclasses.replace(self._found.remote, problem="no longer connected")

    def _refresh_block(self) -> None:
        remote = self._latest()
        now = find.on_channel(remote, self._found.lemon.channel)
        self._gone = "" if now else f"{self._found.name} is no longer on this grove"
        self._found = now or dataclasses.replace(
            self._found,  # its block is drawn as it was, so by the arrangement it had
            remote=dataclasses.replace(
                self._found.remote, problem=remote.problem, heard=remote.heard
            ),
        )
        self._draw()

    def _draw(self) -> None:
        found = self._found
        shown = block_list.lemons(found)
        heading = Text.assemble(
            (found.remote.name, "bold #f2d94e"), f" · {found.block.digit} {found.block.title}"
        )
        problems = [p for p in (_state(found.remote, time.time()), self._gone) if p]
        lines = Table.grid()
        for line in (
            heading,
            *(Text(p, style=colors.ALERT) for p in problems),
            "",
            block_list.drawn(found),
            "",
        ):
            lines.add_row(line)
        if self._said:
            lines.add_row(Text(self._said, style="#f2d94e"))
        lines.add_row(Text(_KEYS, style=colors.MUTED))
        self.query_one(Static).update(lines)
        above = 2 + len(problems)  # the heading, the problems and a blank line
        at = next((i for i, each in enumerate(shown) if each.id == found.id), 0)
        scroll = self.query_one(VerticalScroll)
        self.call_after_refresh(scroll.scroll_to_region, Region(0, above + at, 1, 1), animate=False)

    def _choose(self, by: int) -> None:
        shown = block_list.lemons(self._found)
        at = next(i for i, each in enumerate(shown) if each.id == self._found.id)
        self._found = shown[(at + by) % len(shown)]
        self._draw()

    def _open(self, channel: str | None) -> None:
        if channel and opening.is_far(channel):
            self._told("that lemon runs on another grove again: open it from there")
        elif channel:
            self._open_page(self._found.remote.connection.lemon_page(channel))
            self.dismiss(True)

    def _told(self, what: str) -> None:
        self._said = what
        if self.is_attached:
            self._draw()
        elif what:
            self.app.notify(what)

    def _offer(self, found: find.Found, kind: Kind) -> None:
        """Mark *found* and open the menu for it, or for its tree or block."""
        if find.again(self._read(), found) is None:
            self._told(kept.CHANGED)
            return

        self._found = found
        self._told("")
        name = {"lemon": found.said, "tree": found.tree.label, "block": found.block.title}[kind]

        def do(action: keep_dialog.Action | None) -> None:
            if action == "open":
                self._open(found.lemon.channel)
            elif action:
                keep_dialog.ask(self, found, action, self._told)

        self.app.push_screen(keep_dialog.MenuScreen(name, kind), do)

    def _to_block(self, digit: str) -> None:
        remote = self._latest()
        blocks = remote.grove.blocks
        typed = self._digits + digit
        if not any(b.digit.startswith(typed) for b in blocks):
            typed = digit
        block = next((b for b in blocks if b.digit == typed), None)
        tree = next((t for t in block.trees if t.lemons), None) if block else None
        self._digits = typed
        if block and tree:
            self._found = dataclasses.replace(
                self._found, remote=remote, block=block, tree=tree, lemon=tree.lemons[0]
            )
        elif block or not any(b.digit.startswith(typed) for b in blocks):
            self._digits = ""
            self._told(f"no lemons in block {typed}" if block else f"no block {typed}")
            return
        self._told("")

    def _to_tree(self, key: str) -> None:
        """Read *key* toward a tree's key, as select mode does."""
        found, arrangement = self._found, self._found.remote.grove.arrangement
        counts = keys.lemon_counts(found.block, arrangement)
        read = tree_key.read(self._typed, key, counts, ".$")
        self._typed = read if isinstance(read, tree_key.Partial) else tree_key.Partial()
        if isinstance(read, tree_key.Refused):
            self._told(read.why)
        elif isinstance(read, tree_key.Choice):
            tree = keys.tree_at(found.block, arrangement, read.letter)
            assert tree is not None  # `counts` has its letter
            lemon = tree.lemons[read.place or 0]
            self._offer(
                dataclasses.replace(found, tree=tree, lemon=lemon),
                "tree" if read.place is None else "lemon",
            )

    def _grove(self) -> GroveScreen:
        def load() -> Grove:
            return self._latest().grove

        return GroveScreen(
            load,
            refresh_every=_REFRESH_SECONDS,
            grove=self._found.remote.grove,
            named=lambda: _named(self._latest()),
            read_only=True,
        )

    def on_key(self, event: events.Key) -> None:
        event.stop()
        event.prevent_default()
        key = event.character if event.character and event.is_printable else event.key
        halfway = self._typed != tree_key.Partial()
        if not (key.isdigit() and not halfway):
            self._digits = ""
        if key in ("up", "down"):
            self._typed = tree_key.Partial()
            self._choose(1 if key == "down" else -1)
        elif key == "enter":
            self._offer(self._found, "lemon")
        elif key in ("escape", "tab"):
            self.dismiss(False)
        elif key == "backspace" and not halfway:
            self.app.push_screen(self._grove(), self._open)
        elif key == "backspace":
            self._typed = tree_key.Partial()
        elif key.isdigit() and not halfway:
            self._to_block(key)
        elif key == "#" and not halfway:
            self._offer(self._found, "block")
        elif len(key) == 1:
            self._to_tree(key)
