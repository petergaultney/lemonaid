"""Restart one attached lemon through its configured native resume command."""

import argparse
import json
import sys

from ...audit import events
from ...config import load_config
from ...inbox import db
from . import coordinator, planning, state


def start(
    lemon: str,
    force: bool,
    onto_daemon: bool,
    dry_run: bool = False,
    interactive: bool = False,
    fresh_thread: bool = False,
) -> dict:
    """The restart operation started for *lemon*, as `--status` reports it.

    Raises LookupError, ValueError or OSError when it can't be planned or started.
    """
    with db.connect() as conn:
        plan = planning.build(
            conn, lemon, load_config(), force, onto_daemon, interactive, fresh_thread
        )
    if dry_run:
        return {"phase": "dry-run", "plan": plan}

    token = state.reserve(plan)
    try:
        coordinator.spawn(token)
    except OSError as error:
        state.update(token, "failed", error=str(error))
        raise
    events.record("lemon-restart", plan["lemon_id"], "forced" if force else "", token=token)
    return state.get(token)


def _cmd(args: argparse.Namespace) -> None:
    try:
        if args.status:
            result = state.get(args.status)
        else:
            if not args.lemon:
                raise ValueError("Name one lemon, or use --status OPERATION_ID")
            result = start(
                args.lemon,
                args.force,
                args.onto_daemon,
                args.dry_run,
                args.interactive,
                args.fresh,
            )
        result["resume_command"] = result["plan"]["line"]
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"{result['plan']['lemon_id'] or result['plan']['channel']}: {result['phase']}")
            if token := result.get("token"):
                print(f"lemonaid lemon restart --status {token}")
            if result.get("error"):
                print(result["error"])
                print("Inspect the pane; resume manually with the saved command and environment.")
    except (LookupError, ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "restart",
        help="Stop and resume one lemon in the same tmux pane, or with --fresh, start it on a new thread",
    )
    parser.add_argument("lemon", nargs="?")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow interrupting a turn; ownership checks still apply",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the checked resume plan without stopping anything",
    )
    parser.add_argument(
        "--onto-daemon",
        action="store_true",
        help="Resume a Codex lemon on Codex's shared daemon (--remote unix://) instead of "
        "its own --no-daemon process, so the Codex app can join its thread",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="With --onto-daemon, go ahead in a folder Codex's config has no trust entry "
        "for; its new terminal may stop at Codex's folder-trust prompt for you to answer",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Start a new Codex thread in the same pane instead of resuming this one, with the "
        "lemon's brief if it has one. Use it when the thread is too big to load; the lemon "
        "keeps its model and reasoning effort, but not its old thread's history",
    )
    parser.add_argument("--status", metavar="OPERATION_ID")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=_cmd)
