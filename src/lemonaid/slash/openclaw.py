"""OpenClaw's commands, as its gateway lists them for one session (`commands.list`).

`chat.send` runs a message that starts with one of them as that command, as a chat channel does.
That includes `/model <name>`, which switches the one session and says so in its chat, so lemonaid
only lists the models it takes.
"""

import typing as ty
from collections import abc

from ..harness.models import Model
from ..harness.openclaw import gateway
from ..log import get_logger
from .entry import Command

_log = get_logger("slash.openclaw")

_NATIVE_ONLY = "native"  # a command a chat app's own command menu takes, but not typed text


def _hint(args: abc.Iterable[abc.Mapping]) -> str:
    return " ".join(
        f"<{arg['name']}>" if arg.get("required") else f"[{arg['name']}]" for arg in args
    )


def models(answer: abc.Mapping) -> tuple[Model, ...]:
    """The models a `models.list` *answer* offers, without those it has no credentials for."""
    return tuple(
        Model(
            f"{each['provider']}/{each['id']}",
            str(each.get("name") or each["id"]),
            f"also {each['alias']}" if each.get("alias") else "",
        )
        for each in answer.get("models", [])
        if each.get("available") is not False
    )


def commands(answer: abc.Mapping, offered: tuple[Model, ...] = ()) -> list[Command]:
    """The commands typed text can run, in a `commands.list` *answer*; `/model` takes *offered*."""
    return [
        Command(
            (each.get("textAliases") or [f"/{each['name']}"])[0],
            _hint(each.get("args") or ()),
            str(each.get("description") or ""),
            choices=offered if each["name"] == "model" else (),
        )
        for each in answer.get("commands", [])
        if each.get("scope") != _NATIVE_ONLY
    ]


def ask(session_key: str) -> dict[str, ty.Any]:
    """The params that name *session_key* in a request. The gateway refuses a session of any agent
    but the default one unless the request names its agent."""
    agent = session_key.split(":")[1] if session_key.startswith("agent:") else ""
    return {"sessionKey": session_key, **({"agentId": agent} if agent else {})}


def _offered(session_key: str, cli: str, timeout: float) -> tuple[Model, ...]:
    try:
        return models(gateway.call(cli, "models.list", ask(session_key), timeout))
    except OSError as error:  # the commands are still worth listing
        _log.warning("the gateway listed no models for %s: %s", session_key, error)
        return ()


def read(session_key: str, cli: str, timeout: float) -> list[Command]:
    """Raises OSError when the gateway doesn't answer."""
    answer = gateway.call(cli, "commands.list", {**ask(session_key), "includeArgs": True}, timeout)
    return commands(answer, _offered(session_key, cli, timeout))
