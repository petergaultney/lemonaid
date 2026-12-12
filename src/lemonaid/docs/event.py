"""`lemonaid hooks docs-event`: doc delivery for a harness lemonaid has no hooks for. That
harness's own plugin calls it at its hook points with one JSON object on stdin, and adds
what it prints to the lemon's context, so lemonaid needs to know nothing about it.

- `{"event": "turn", "session", "transcript", "cwd", "prompt"}` at the start of a turn:
  the lemon's packages when the turn begins a context window (a new session or
  transcript, or the first turn after a `restart`), else any package doc new to its
  window, and the docs whose `prompt` triggers match the user's message.
- `{"event": "tool", "session", "cwd", "commands", "written", "created"}` before a tool
  call runs: the docs its shell commands and the files it writes or creates trigger.
  Paths are relative to `cwd`. A `before` trigger refuses the call once.
- `{"event": "restart", "session"}`: begin a new window at the next turn, after a
  compaction or a failed turn.

It prints `{"context": ..., "refusal": ...}`; a nonempty refusal means refuse the call
with it as the reason. Without `[docs] roots` it prints nothing.
"""

import datetime
import json
import sys
from collections import abc
from pathlib import Path

from ..config import Config, load_config
from ..log import get_logger
from . import compose, deliveries, hook, mode, triggers, turn_start

_log = get_logger("docs.event")


def _strings(value: object) -> tuple[str, ...]:
    return tuple(v for v in value if isinstance(v, str)) if isinstance(value, list) else ()


def _paths(cwd: Path, value: object) -> tuple[Path, ...]:
    return tuple(cwd / Path(p).expanduser() for p in _strings(value))


def _tool(data: abc.Mapping, config: Config, base: dict) -> compose.Outcome:
    cwd = Path(str(data.get("cwd") or Path.home()))
    action = triggers.Action(
        commands=_strings(data.get("commands")),
        written=_paths(cwd, data.get("written")),
        created=_paths(cwd, data.get("created")),
    )
    return hook.act(action, cwd, True, config, base)


def outcome(data: abc.Mapping, harness: str, config: Config) -> compose.Outcome:
    """What the event *data* from *harness* gives its lemon, and its log lines."""
    session, event = str(data.get("session") or ""), data.get("event")
    if not session:
        return compose.Outcome([])

    if event == "restart":
        turn_start.restart(harness, session)
        return compose.Outcome([])

    base = {
        "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "harness": harness,
        "session": session,
        "mode": mode.current(harness, session, "", config.docs),
        "event": event,
    }
    if event == "turn":
        return turn_start.turn(data, config, base)
    if event == "tool":
        return _tool(data, config, base)

    _log.warning("unknown docs event %r from %s", event, harness)
    return compose.Outcome([])


def handle(harness: str) -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        _log.warning("docs-event from %s is not JSON: %s", harness, e)
        return

    config = load_config()
    if not isinstance(data, dict) or not config.docs.roots:
        return

    try:
        result = outcome(data, harness, config)
        deliveries.append(result.entries)
    except Exception:  # the command's top level: a failure must deliver nothing
        _log.exception("docs-event from %s failed on %s", harness, data.get("event"))
        return

    print(json.dumps({"context": result.context, "refusal": result.refusal}))
