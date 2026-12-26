"""What the inbox asks a harness about the sessions behind its rows."""

import dataclasses
from collections import abc

from . import db


@dataclasses.dataclass(frozen=True)
class HarnessSessions:
    name: str
    gone: abc.Callable[[abc.Sequence[db.Notification]], set[str]]
    """The channels of those of its rows whose conversation is gone."""
