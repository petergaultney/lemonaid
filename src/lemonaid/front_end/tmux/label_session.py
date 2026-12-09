"""One label client's control connection: commands in, each answered in order.

It lists two things, each again whenever tmux reports it may have changed, with at most
one listing of each in flight: every window's label inputs, to relabel those whose inputs
or lemon changed (all of them when `[tmux-window]` changed), and every client and pane, to
keep as `pane_state` for readers that would otherwise run `tmux` themselves.
"""

import collections
import functools
import subprocess
import threading
import typing as ty

from ...config import TmuxWindowConfig, load_config
from ...log import get_logger
from ...watch import waiter_lock
from . import lemon_label, pane_lemons, pane_state, window_labels

_log = get_logger("tmux.label_session")

Listing = ty.Literal["windows", "panes"]
Labelled = dict[str, tuple[window_labels.Window, pane_lemons.Lemon | None]]  # by window ID

# Nothing about a pane changes when a brief is attached to its lemon, so with a lemon
# label set the windows are also listed when someone switches windows or sessions, or a
# window's active pane changes.
SWITCH_NOTIFICATIONS = (
    "%window-pane-changed ",
    "%session-window-changed ",
    "%client-session-changed ",
)


def listings_for(line: str, keeps_panes: bool, labels_lemons: bool) -> set[Listing]:
    if line.startswith(f"%subscription-changed {window_labels.SUBSCRIPTION} "):
        return {"windows"}

    listings: set[Listing] = set()
    if keeps_panes and line.startswith(
        (f"%subscription-changed {pane_state.SUBSCRIPTION} ", *pane_state.NOTIFICATIONS)
    ):
        listings.add("panes")
    if labels_lemons and line.startswith(SWITCH_NOTIFICATIONS):
        listings.add("windows")
    return listings


def stale(labelled: Labelled, listed: Labelled) -> list[str]:
    return [window_id for window_id, now in listed.items() if labelled.get(window_id) != now]


class Session:
    def __init__(self, process: subprocess.Popen[str], socket: str = "") -> None:
        self.process = process
        self.socket = socket  # "" keeps no pane state and finds no lemons
        self.awaiting: collections.deque[str] = collections.deque()  # each sent command's kind
        self.sending = threading.Lock()  # the stopping thread sends too
        self.labelled: Labelled = {}
        self.window_config = TmuxWindowConfig()  # as the last relabel read it
        self.listing: set[Listing] = set()
        self.changed_while_listing: set[Listing] = set()
        self.clients: list[str] = []
        self.keeping: ty.IO[str] | None = None  # the pane state's lock, once it is current
        self.tried_keeping = False

    def send(self, command: str, kind: str = "") -> None:
        """Send one command, which tmux answers with one response block."""
        assert self.process.stdin is not None
        with self.sending:
            self.awaiting.append(kind)
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()

    def ask(self, listing: Listing) -> None:
        if listing in self.listing:
            self.changed_while_listing.add(listing)
            return

        self.listing.add(listing)
        if listing == "windows":
            self.send(f"list-windows -a -F {window_labels.quoted(window_labels.FIELDS)}", "windows")
        else:
            fields = window_labels.quoted(pane_state.listing(pane_state.CLIENT_FIELDS))
            self.send(f"list-clients -F {fields}", "clients")
            fields = window_labels.quoted(pane_state.listing(pane_state.PANE_FIELDS))
            self.send(f"list-panes -a -F {fields}", "panes")

    def relabel(self, lines: list[str]) -> None:
        config = load_config().tmux_window
        if config != self.window_config:
            self.labelled = {}  # every label may change, as when the template is edited
            self.window_config = config
        lemons = pane_lemons.read(self.socket) if config.lemon_label else {}
        windows = [listed for listed in map(window_labels.parse, lines) if listed]
        listed: Labelled = {
            w.window_id: (w, lemons.get((w.pane_id, w.server_start))) for w, _ in windows
        }
        lemon_marks = {w.window_id: lemon_mark for w, lemon_mark in windows}
        commands: list[str] = []
        for window_id in stale(self.labelled, listed):
            window, lemon = listed[window_id]
            labeller = (
                functools.partial(lemon_label.label, config.lemon_label, lemon) if lemon else None
            )
            labels = window_labels.labels(window, config.named_processes, labeller)
            shown_lemon = lemon.name if lemon and labels.from_labeller else ""
            commands.extend(
                window_labels.set_commands(window_id, labels, shown_lemon, lemon_marks[window_id])
            )
        self.labelled = listed
        for command in commands:
            self.send(command)

    def keep(self, panes: list[str]) -> None:
        pane_state.publish(self.socket, self.clients, panes)
        if not self.tried_keeping:
            self.tried_keeping = True
            self.keeping = waiter_lock.acquire(pane_state.lock_path(self.socket))
            if self.keeping is None:
                _log.warning("another process keeps the pane state of %s", self.socket)

    def listed(self, kind: str, lines: list[str]) -> None:
        """Handle the answer to one listing command; *lines* is empty when tmux refused it."""
        if kind == "clients":
            self.clients = lines
            return

        if kind == "windows":
            self.relabel(lines)
        elif self.socket:
            self.keep(lines)
        listing: Listing = "windows" if kind == "windows" else "panes"
        self.listing.discard(listing)
        if listing in self.changed_while_listing:
            self.changed_while_listing.discard(listing)
            self.ask(listing)

    def close(self) -> None:
        if self.keeping is not None:
            self.keeping.close()
            self.keeping = None
