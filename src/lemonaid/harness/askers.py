"""Which harness's questions lemonaid can read and answer."""

from .claude import asker
from .questions import Asker


def of(channel: str) -> Asker | None:
    match channel.partition(":")[0]:
        case "claude":
            return asker.ASKER
        case _:
            return None
