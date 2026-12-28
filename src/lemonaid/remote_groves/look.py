"""Looking around a lemon on another grove: its whole block, then its grove."""

import dataclasses
import time
from collections import abc

from rich.table import Column, Table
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
from ..grove.tui.frame import Grove
from ..grove.tui.screen import GroveScreen
from . import find, keep_dialog, opening, snapshots
from .snapshots import Remote

_REFRESH_SECONDS = 2.0
_COLUMNS = 8  # what `_row` gives
_KEYS = (
    "enter opens its page · ↑↓ choose · space selects · k keeps or follows it here"
    " · g its whole grove · esc goes back"
)


def _state(remote: Remote, now: float) -> str:
    if not remote.problem:
        return ""

    return f"offline, as it was {status.age(now - remote.heard)}: {remote.problem}"


def _named(remote: Remote) -> grove_name.GroveName:
    return grove_name.GroveName(
        remote.name + (" (offline)" if remote.problem else ""),
        (remote.data.get("named") or {}).get("color", ""),
    )


def _in_block(found: find.Found) -> list[find.Found]:
    """Every lemon of its block, a tree at a time."""
    return [
        dataclasses.replace(found, tree=tree, lemon=lemon)
        for tree in found.block.trees
        for lemon in tree.lemons
    ]


def _row(found: find.Found, chosen: bool, selected: bool) -> list[Text]:
    lemon = found.lemon
    color = colors.fill(lemon.status) or colors.IDLE
    return [
        Text(("▸" if chosen else " ") + ("✓" if selected else " "), style="bold #f2d94e"),
        Text(found.key, style=colors.MUTED),
        Text.assemble(
            "" if lemon is found.tree.lemons[0] else "  ",  # under its tree's first
            ("● ", color),
            f"{lemon.emoji} " if lemon.emoji else "",
            (found.name, "bold"),
        ),
        Text(lemon.name if lemon.name != found.name else ""),
        Text(lemon.status or ("working" if lemon.working else ""), style=color),
        Text(" ".join(number for number, _ in lemon.prs)),
        Text(" ".join(filter(None, (lemon.model, lemon.context))), style=colors.MUTED),
        Text(lemon.age, style=colors.MUTED),
    ]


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
        self._selected: dict[str, str] = {}  # the Lemon-ID of each to keep together, by channel
        self._said = ""  # what the last choice to keep or follow did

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
        table = Table.grid(*(Column(no_wrap=True) for _ in range(_COLUMNS)), padding=(0, 1))
        shown = _in_block(found)
        for each in shown:
            chosen = each.id == found.id
            table.add_row(
                *_row(each, chosen, each.lemon.channel in self._selected),
                style="on #2d3442" if chosen else "",
            )
        heading = Text.assemble(
            (found.remote.name, "bold #f2d94e"), f" · {found.block.digit} {found.block.title}"
        )
        problems = [p for p in (_state(found.remote, time.time()), self._gone) if p]
        lines = Table.grid()
        for line in (heading, *(Text(p, style=colors.ALERT) for p in problems), "", table, ""):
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
        shown = _in_block(self._found)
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

    def _toggle(self) -> None:
        lemon = self._found.lemon
        if self._selected.pop(lemon.channel, None) is None:
            self._selected[lemon.channel] = lemon.lemon_id
        self._draw()

    def _keep(self) -> None:
        selected = [
            each
            for each in _in_block(self._found)
            if self._selected.get(each.lemon.channel) == each.lemon.lemon_id
        ]
        if len(selected) < len(self._selected):
            self._selected = {}
            self._told("a lemon you selected has left this block: select again")
            return

        keep_dialog.ask(self, self._found, selected, self._told)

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
        if event.key in ("up", "down"):
            self._choose(1 if event.key == "down" else -1)
        elif event.key == "enter":
            self._open(self._found.lemon.channel)
        elif event.key == "space":
            self._toggle()
        elif event.key == "k":
            self._keep()
        elif event.key == "g":
            self.app.push_screen(self._grove(), self._open)
        elif event.key in ("escape", "backspace", "tab", "q"):
            self.dismiss(False)
