"""What bootstrap changed, saved so that undo reverses that and nothing the user had before."""

import dataclasses
import json
from pathlib import Path

from ... import tmux


@dataclasses.dataclass(frozen=True)
class Record:
    lemons: dict[str, str] = dataclasses.field(default_factory=dict)  # starter slug to Brief-ID
    servers: dict[str, str] = dataclasses.field(default_factory=dict)  # slug to `server()`
    hooks: bool = False  # there were no lemonaid hooks before
    follow: list[str] = dataclasses.field(default_factory=list)  # sockets it was turned on for
    mouse: dict[str, str] = dataclasses.field(default_factory=dict)  # slug to `server()`
    keys: dict[str, str] = dataclasses.field(default_factory=dict)  # `server()` to what it did


def server(socket: str | None = None) -> str:
    """The running tmux server as socket and pid, which a restarted one doesn't share, or ""."""
    return tmux.run(["display-message", "-p", "#{socket_path}\t#{pid}"], socket).stdout.strip()


def same_server(recorded: str) -> bool:
    return bool(recorded) and server(socket_of(recorded)) == recorded


def socket_of(recorded: str) -> str:
    return recorded.partition("\t")[0]


def _path() -> Path:
    return tmux.navigation.get_state_path() / "bootstrap.json"


def load() -> Record:
    path = _path()
    return Record(**json.loads(path.read_text())) if path.exists() else Record()


def save(record: Record) -> None:
    _path().write_text(json.dumps(dataclasses.asdict(record), indent=2) + "\n")


def started(slug: str, lemon_id: str, on: str) -> None:
    now = load()
    save(
        dataclasses.replace(
            now, lemons={**now.lemons, slug: lemon_id}, servers={**now.servers, slug: on}
        )
    )
