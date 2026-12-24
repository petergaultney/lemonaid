"""A brief's threads, as a brief view draws them."""

from collections import abc
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Collapsible, Label, Static

from .... import threads
from ....brief import render
from ....config import KeybindingsConfig

Place = tuple[Path, int]  # a section's brief, and the number of a thread in it


def places(sections: abc.Iterable[render.Section]) -> list[Place]:
    return [(s.path, entry.number) for s in sections if s.path for entry in s.asked]


def following(available: abc.Sequence[Place], current: Place | None) -> Place | None:
    """The thread after *current*, back to the first after the last."""
    if not available:
        return None

    return available[(available.index(current) + 1) % len(available) if current in available else 0]


def hint(kb: KeybindingsConfig, available: abc.Sequence[Place], current: Place | None) -> str:
    return " \u00b7 ".join(
        part
        for part in (
            kb.new_thread and f"{kb.new_thread} start a thread",
            kb.next_thread and available and f"{kb.next_thread} threads ({len(available)})",
            kb.reply_thread and current in available and f"{kb.reply_thread} reply",
            kb.fold_thread and current in available and f"{kb.fold_thread} collapse",
            kb.delete_thread and current in available and f"{kb.delete_thread} delete",
        )
        if part
    )


def _turn(turn: threads.record.Turn, text: Widget, yours: bool) -> tuple[Widget, Widget]:
    who = Static(Content(f"{'You' if yours else turn.who} \u00b7 {turn.at}"), classes="who")
    for widget in (who, text):
        widget.set_class(yours, "yours")
    return who, text


class Entry(Collapsible):
    """One thread, each turn under a line saying whose it is."""

    DEFAULT_CSS = """
    Entry {
        padding: 0;
        border-top: none;
        background: transparent;
    }
    Entry > CollapsibleTitle {
        width: 100%;
        text-style: bold;
    }
    Entry.current > CollapsibleTitle {
        text-style: reverse;
    }
    Entry .who {
        color: $accent;
        text-style: bold;
    }
    Entry .yours {
        background: $boost;
    }
    Entry .who.yours {
        color: $text;
    }
    """

    def __init__(self, path: Path, entry: threads.record.Entry, said: abc.Sequence[Widget]) -> None:
        super().__init__(
            *(
                widget
                for turn, text in zip(entry.turns, said, strict=True)
                for widget in _turn(turn, text, not turn.lemon)
            ),
            *(
                [Static(Content(note), classes="brief-unanswered")]
                if (note := threads.record.note(entry))
                else []
            ),
            title=Content(f"T{entry.number}: {entry.title}"),  # a str would be read as markup
            collapsed=entry.collapsed,
        )
        self.place: Place = (path, entry.number)
        self.entry = entry
        self.kept_collapsed = entry.collapsed  # what the brief says


class DeleteScreen(ModalScreen[bool]):
    CSS = """
    DeleteScreen {
        align: center middle;
    }

    DeleteScreen > Vertical {
        width: 80%;
        max-width: 100;
        height: auto;
        padding: 1 2;
        background: $surface;
        border: thick $error;
    }

    DeleteScreen .hint {
        color: $text-muted;
        text-style: italic;
        padding-top: 1;
    }
    """

    BINDINGS = [
        ("enter", "dismiss(True)", "Delete"),
        ("escape", "dismiss(False)", "Cancel"),
    ]

    def __init__(self, entry: threads.record.Entry) -> None:
        super().__init__()
        self._entry = entry

    def compose(self) -> ComposeResult:
        open_still = self._entry.waiting or self._entry.asks
        what = "tell the lemon it is withdrawn" if open_still else "all that was said in it"
        with Vertical():
            yield Label(
                f"Delete T{self._entry.number} and {what}? {self._entry.title}", markup=False
            )
            yield Label("Enter to delete for good, Escape to keep it", classes="hint")
