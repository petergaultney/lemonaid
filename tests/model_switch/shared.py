"""A stand-in terminal that draws a `/model` picker and answers its keys."""

import dataclasses
from collections import abc

from lemonaid.config import Config
from lemonaid.front_end import interface
from lemonaid.inbox import db

CLAUDE, CODEX = "\u276f", "\u203a"  # each harness's marker of the line its arrow keys are on
COMPOSER = "\u2500" * 40 + "\n\u276f \n" + "\u2500" * 40


def row(channel: str, **metadata: object) -> db.Notification:
    with db.connect() as conn:
        db.register_working(conn, channel, "", name="x", metadata=metadata, switch_source="tmux")
        found = db.get_by_channel(conn, channel, unread_only=False)
    assert found is not None
    return found


@dataclasses.dataclass
class Terminal:
    draw: abc.Callable[["Terminal"], str]
    on_key: abc.Callable[["Terminal", str], None]
    showing: str = ""  # which picker is open
    at: int = 0
    unfolded: bool = False
    notice: str = ""  # under the composer
    keys: list[str] = dataclasses.field(default_factory=list)

    def prompt(self, row: db.Notification, config: Config, text: str) -> str:
        assert text == "/model"
        self.showing = "model"
        return ""

    def press(self, row: db.Notification, presses: abc.Sequence[interface.Press]) -> str:
        for each in presses:
            self.keys.append(each.keys)
            self.on_key(self, each.keys)
        return ""

    def front_end(self) -> interface.FrontEnd:
        return interface.FrontEnd(
            None,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            None,
            self.prompt,
            screen=lambda row: self.draw(self),
            press=self.press,
        )
