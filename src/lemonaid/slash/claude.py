"""Claude Code's commands, as it reports them to a client of its SDK.

A headless `claude` answers the SDK's `initialize` request with every command a session in that
directory takes: its built-ins, the user's and the project's commands and skills, and its
plugins'. It answers before any model is asked anything, and with hooks off it starts no
session a hook would report.
"""

import json
import shutil
import subprocess
from collections import abc
from pathlib import Path

from ..harness.models import Model
from ..log import get_logger
from .entry import Command

_log = get_logger("slash.claude")

_ARGV = (
    "-p",
    *("--settings", json.dumps({"disableAllHooks": True})),
    *("--input-format", "stream-json", "--output-format", "stream-json", "--verbose"),
    "--no-session-persistence",
)
_ASK = {"type": "control_request", "request_id": "commands", "request": {"subtype": "initialize"}}
_GONE = ("(removed)", "Renamed to")  # how it describes a command it keeps only to explain


def _shown(found: abc.Mapping) -> bool:
    name, about = str(found.get("name", "")), str(found.get("description", ""))
    return bool(name) and not name.startswith("__") and not about.startswith(_GONE)


def _about(found: abc.Mapping) -> str:
    """Claude leaves auto mode, and stays out of it, on a model that doesn't support it."""
    about = str(found.get("description") or "")
    return about if found.get("supportsAutoMode") else f"{about} (no auto mode)".strip()


def _models(found: abc.Iterable[abc.Mapping]) -> tuple[Model, ...]:
    return tuple(
        Model(
            str(each["value"]),
            str(each.get("displayName") or each["value"]),
            _about(each),
            str(each.get("resolvedModel") or ""),
        )
        for each in found
        if each.get("value")
    )


def commands(answer: abc.Iterable[str], notes: abc.Mapping[str, str]) -> list[Command]:
    """The commands in *answer*, its output's lines, with *notes* by command name."""
    for line in answer:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if message.get("type") != "control_response":
            continue

        reply = message.get("response", {}).get("response", {})
        models = _models(reply.get("models") or [])
        return [
            Command(
                f"/{each['name']}",
                str(each.get("argumentHint") or ""),
                str(each.get("description") or ""),
                notes.get(each["name"], ""),
                models if each["name"] == "model" else (),
            )
            for each in reply.get("commands", [])
            if _shown(each)
        ]
    raise ValueError("claude answered no initialize request")


def read(cwd: Path, notes: abc.Mapping[str, str], timeout: float) -> list[Command]:
    """What a Claude session in *cwd* takes. Raises OSError when `claude` can't say."""
    claude = shutil.which("claude")
    if claude is None:
        raise OSError("claude is not on this machine's PATH")

    try:
        done = subprocess.run(
            [claude, *_ARGV],
            input=json.dumps(_ASK) + "\n",
            capture_output=True,
            text=True,
            cwd=cwd if cwd.is_dir() else None,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise OSError(f"claude took longer than {timeout:g}s to list its commands") from error

    try:
        return commands(done.stdout.splitlines(), notes)
    except ValueError as error:
        _log.warning("claude listed no commands: %s", done.stderr.strip()[-500:])
        raise OSError(str(error)) from error
