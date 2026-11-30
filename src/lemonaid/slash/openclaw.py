"""OpenClaw's commands, as its gateway lists them for one session (`commands.list`).

`chat.send` runs a message that starts with one of them as that command, as a chat channel does.
"""

import typing as ty
from collections import abc

from ..harness.openclaw import gateway
from .entry import Command

_NATIVE_ONLY = "native"  # a command a chat app's own command menu takes, but not typed text


def _hint(args: abc.Iterable[abc.Mapping]) -> str:
    return " ".join(
        f"<{arg['name']}>" if arg.get("required") else f"[{arg['name']}]" for arg in args
    )


def commands(answer: abc.Mapping) -> list[Command]:
    """The commands typed text can run, in a `commands.list` *answer*."""
    return [
        Command(
            (each.get("textAliases") or [f"/{each['name']}"])[0],
            _hint(each.get("args") or ()),
            str(each.get("description") or ""),
        )
        for each in answer.get("commands", [])
        if each.get("scope") != _NATIVE_ONLY
    ]


def ask(session_key: str) -> dict[str, ty.Any]:
    """`commands.list`'s params for *session_key*. The gateway refuses a session of any agent
    but the default one unless the request names its agent."""
    agent = session_key.split(":")[1] if session_key.startswith("agent:") else ""
    return {"sessionKey": session_key, "includeArgs": True, **({"agentId": agent} if agent else {})}


def read(session_key: str, cli: str, timeout: float) -> list[Command]:
    """Raises OSError when the gateway doesn't answer."""
    return commands(gateway.call(cli, "commands.list", ask(session_key), timeout))
