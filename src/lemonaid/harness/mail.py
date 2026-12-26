"""What reading a lemon's mailbox takes of its harness."""

import dataclasses
from collections import abc


def _nothing_held() -> dict[str, str]:
    return {}


@dataclasses.dataclass(frozen=True)
class Mail:
    mid_turn: str = "it reads its mailbox when this turn ends"
    """How a message reaches a lemon whose turn is open."""
    unarmed: str = "it is idle with no mailbox waiter"
    """Why an idle lemon with no waiter won't read one."""
    held: abc.Callable[[], dict[str, str]] = _nothing_held
    """Why each lemon will not read its messages although its harness runs, by channel. A lemon
    with nothing wrong is left out."""
    recovery: str = ""
    """Where the steps for a lemon in `held` are."""
    on_terminal: bool = True
    """Its lemons run on terminals, so a process check can say where one is."""
