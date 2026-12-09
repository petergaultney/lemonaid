"""Each window's tab label, as `window_status` formats it, for the label client to store.

A window's label depends on its active pane's paths, command, title and pid, so the
client lists those for every window and relabels a window when they change. With
`[tmux-window] lemon_label` set it also depends on the lemon in that pane, which
`pane_lemons` finds by the pane's ID and its server's start time.
"""

import typing as ty
from collections import abc

from ... import window_status

SUBSCRIPTION = "lemonaid-labels"
LABEL = "@lemonaid_label"
CURRENT_LABEL = "@lemonaid_label_current"  # the active window's variant
LEMON = "@lemonaid_lemon"  # the lemon's name while the labels are its lemon label; unset otherwise

# Changes whenever any window's label inputs do; only its changing matters.
CHANGES = (
    "#{S:#{W:#{window_id}|#{pane_path}|#{pane_current_path}|#{pane_current_command}"
    "|#{pane_pid}|#{pane_title};}}"
)
# Tab-separated, the title last because it may hold tabs.
FIELDS = (
    "#{window_id}\t#{pane_path}\t#{pane_current_path}\t#{pane_current_command}"
    f"\t#{{pane_pid}}\t#{{pane_id}}\t#{{start_time}}\t#{{{LEMON}}}\t#{{pane_title}}"
)


class Window(ty.NamedTuple):
    window_id: str
    pane_path: str
    pane_current_path: str
    command: str
    pane_pid: str
    pane_id: str
    server_start: str  # as a lemon's hook records it beside the pane ID
    title: str


class Listed(ty.NamedTuple):
    window: Window
    lemon_mark: str  # its `LEMON` as listed; "" when unset


def parse(line: str) -> Listed | None:
    parts = line.split("\t", 8)
    if len(parts) != 9 or not parts[0].startswith("@"):
        return None
    *inputs, lemon_mark, title = parts
    return Listed(Window(*inputs, title), lemon_mark)


class Labels(ty.NamedTuple):
    inactive: str  # for a window that isn't current
    active: str  # for one that is
    from_labeller: bool  # whether the labeller supplied them


def labels(
    window: Window,
    named_processes: abc.Collection[str],
    labeller: abc.Callable[[str], str | None] | None = None,
) -> Labels:
    supplied: set[str] = set()  # what *labeller* gave, to tell whether a label is its

    def recorded(harness: str) -> str | None:
        assert labeller is not None
        text = labeller(harness)
        if text:
            supplied.add(text)
        return text

    def label(active: bool) -> str:
        return window_status.format_window(
            window.pane_path or window.pane_current_path,
            window.command or None,
            window.title or None,
            active,
            window.pane_pid or None,
            named_processes=named_processes,
            labeller=recorded if labeller else None,
        )

    inactive, active = label(False), label(True)
    return Labels(inactive, active, inactive in supplied or active in supplied)


def quoted(value: str) -> str:
    """A tmux command argument that reads back as *value*; tmux parses quotes as a shell does."""
    return "'" + value.replace("'", "'\\''") + "'"


def set_commands(window_id: str, labels: Labels, lemon_name: str, lemon_mark: str) -> list[str]:
    """One command each, since a control client gets one response per command. `LEMON` goes
    from *lemon_mark* to *lemon_name*, "" unsetting it, and is written only when they differ.

    tmux can draw the tabs between any two commands, so an old mark is unset before the
    labels change and a new one set after. A tab drawn between them shows a format's own
    fallback, never labels under another lemon's mark or none.
    """
    labels_commands = [
        f"set-option -w -t {window_id} {LABEL} {quoted(labels.inactive)}",
        f"set-option -w -t {window_id} {CURRENT_LABEL} {quoted(labels.active)}",
    ]
    if lemon_name == lemon_mark:
        return labels_commands
    return [
        *([f"set-option -w -u -t {window_id} {LEMON}"] if lemon_mark else []),
        *labels_commands,
        *([f"set-option -w -t {window_id} {LEMON} {quoted(lemon_name)}"] if lemon_name else []),
    ]
