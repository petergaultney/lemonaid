"""Lemonaid's docs for OpenClaw sessions, from its plugin's events.

OpenClaw lets a plugin add to a lemon's context only at a turn's start, so a turn's
start is when a session is given its packages and its `prompt` triggers' docs (see
`docs.turn_start`). A tool call's `command`, `edit` and `create` triggers work as they
do in Claude Code and Codex: a `before` trigger's first match refuses the call with its
doc as the reason. Any other doc a tool call is given goes back to the plugin, which
steers it into the running turn, or queues it for the next turn when it can't.

Nothing here runs without `[docs] roots`.
"""

import datetime
from pathlib import Path

from ...config import Config
from ...docs import compose, deliveries, hook, mode, turn_start

HARNESS = "openclaw"


def _base(session_key: str, event: str, config: Config) -> dict:
    return {
        "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "harness": HARNESS,
        "session": session_key,
        "mode": mode.current(HARNESS, session_key, "", config.docs),
        "event": event,
    }


def turn(data: dict, config: Config) -> str:
    """The context the turn *data* starts is given; "" for none."""
    if not config.docs.roots:
        return ""

    key = str(data["session_key"])
    given = turn_start.turn(data, config, _base(key, "TurnStart", config))
    deliveries.append(given.entries)
    return given.context


def _creating(data: dict) -> dict:
    """*data*, saying the call creates its file when it is a `write` to a path not there yet.
    Claude Code's `Write` says so in its result, which an OpenClaw call has none of before it runs."""
    path = (data.get("tool_input") or {}).get("path")
    if data.get("tool_name") != "write" or not isinstance(path, str) or not path:
        return data

    exists = (Path(data.get("cwd") or Path.home()) / Path(path).expanduser()).exists()
    return data if exists else {**data, "tool_response": {"type": "create"}}


def tool(data: dict, config: Config) -> compose.Outcome:
    """What the tool call *data* is given before it runs."""
    if not config.docs.roots:
        return compose.Outcome([])

    call = _creating({**data, "session_id": data["session_key"]})
    given = hook.outcome(call, HARNESS, config)
    deliveries.append(given.entries)
    return given


def restart(session_key: str, config: Config) -> None:
    if config.docs.roots:
        turn_start.restart(HARNESS, session_key)
