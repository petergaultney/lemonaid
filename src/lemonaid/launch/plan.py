"""What `lemon start` types into a new shell, and the environment it starts the shell with."""

import argparse
import dataclasses
import sys
from pathlib import Path

from .. import docs, launch_token, untracked
from ..config import Config
from . import command, handoff, harness_launches, options


@dataclasses.dataclass(frozen=True)
class Plan:
    harness: str
    given: handoff.Handoff
    typed: str  # the line typed into the new shell
    environment: dict[str, str]  # the new shell's
    token: str  # the launch token a waiting brief is keyed on; "" without --brief


def plan(args: argparse.Namespace, config: Config, directory: Path) -> tuple[Plan | None, str]:
    """What to type, and with which environment, to start the lemon *args* asks for."""
    try:
        resolved = options.selected(config.tmux_session, args)
    except ValueError as error:
        return None, str(error)

    if not resolved.line.strip():
        return None, f"Lemon {resolved.lemon!r} has no harness command"

    if getattr(args, "untracked", False) and (args.brief or args.parent or args.group):
        return (
            None,
            "--untracked can't take --brief, --parent or --group: an untracked lemon never claims a brief",
        )

    given, error = handoff.prepare(
        args.brief,
        args.parent,
        args.name,
        tuple(args.group),
        semantic_name=getattr(args, "semantic_name", False),
    )
    if error:
        return None, error

    if given.brief and (error := harness_launches.unclaimable(resolved.line, resolved.harness)):
        return None, error

    started = docs.launch.prepare(
        getattr(args, "docs", ""),
        directory,
        handoff.docs_kin(given),
        config,
        resolved.line,
        resolved.harness,
    )
    if started.warning:
        print(f"Warning: {started.warning}", file=sys.stderr)
    token = launch_token.new() if given.brief else ""
    writable = command.writable_roots(config.tmux_session)
    line = resolved.line
    if server := harness_launches.server(line, resolved.harness):
        try:
            line = harness_launches.bind(
                server,
                line,
                writable,
                directory,
                handoff.session_title(given),
                token,
                not getattr(args, "untracked", False),
                resolved.harness,
            )
        except ValueError as error:
            return None, str(error)

    typed, environment = command.harness_line(
        line,
        directory,
        handoff.first_prompt(given, args.prompt),
        writable,
        handoff.session_title(given),
        started.docs_flags,
        resolved.harness,
    )
    return Plan(
        resolved.lemon,
        given,
        typed,
        {
            **environment,
            **started.environment,
            **({launch_token.ENV: token} if token else {}),
            **({untracked.ENV: "1"} if getattr(args, "untracked", False) else {}),
        },
        token,
    ), ""


def result(plan: Plan, directory: Path, **where: str) -> dict:
    given = plan.given
    return {
        **where,
        "dir": str(directory),
        "harness": plan.harness,
        "brief": str(given.brief) if given.brief else None,
        "lemon_id": given.link[0] if given.link else None,
        "parent": given.link[1] if given.link else None,
        "groups": list(given.groups),
        "name": given.name or None,
    }
