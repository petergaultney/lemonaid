"""The questions you asked a lemon and its answers, as a brief view draws them."""

from collections import abc
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Collapsible, Label, Static

from ....brief import qa, render
from ....config import KeybindingsConfig

Place = tuple[Path, int]  # a section's brief, and the number of a question in it


def places(sections: abc.Iterable[render.Section]) -> list[Place]:
    return [(s.path, entry.number) for s in sections if s.path for entry in s.asked]


def following(available: abc.Sequence[Place], current: Place | None) -> Place | None:
    """The question after *current*, back to the first after the last."""
    if not available:
        return None

    return available[(available.index(current) + 1) % len(available) if current in available else 0]


def hint(kb: KeybindingsConfig, available: abc.Sequence[Place], current: Place | None) -> str:
    return " \u00b7 ".join(
        part
        for part in (
            kb.ask and f"{kb.ask} ask it something",
            kb.next_answer and available and f"{kb.next_answer} Q&A ({len(available)})",
            kb.fold_answer and current in available and f"{kb.fold_answer} collapse",
            kb.delete_answer and current in available and f"{kb.delete_answer} delete",
        )
        if part
    )


class Entry(Collapsible):
    """One question, its answer below it."""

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
    """

    def __init__(self, path: Path, entry: qa.Entry, answer: Widget) -> None:
        super().__init__(
            answer if entry.answer else Static("No answer yet", classes="brief-unanswered"),
            title=Content(f"Q{entry.number}: {entry.question}"),  # a str would be read as markup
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

    def __init__(self, entry: qa.Entry) -> None:
        super().__init__()
        self._entry = entry

    def compose(self) -> ComposeResult:
        what = "its answer" if self._entry.answer else "tell the lemon it is withdrawn"
        with Vertical():
            yield Label(
                f"Delete Q{self._entry.number} and {what}? {self._entry.question}", markup=False
            )
            yield Label("Enter to delete for good, Escape to keep it", classes="hint")
