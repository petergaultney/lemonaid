"""`lemonaid bootstrap`: start an HQ lemon and a setup lemon, and open tmux on them."""

import argparse
import datetime
import os
import subprocess
import sys
import time
from pathlib import Path

from ....brief import attached, store
from ....config import load_config
from ....harness.claude import install_hooks, trust
from ....inbox import db, pins
from ....log import get_logger
from .. import command
from . import changes, keys, pair, ready, starting, undo

_log = get_logger("bootstrap")

_PIN_WAIT_SECONDS = 15
_DESCRIPTION = """Starts two Claude sessions (lemons) in tmux, each with a brief: an HQ, which keeps
track of the others, and one that sets lemonaid up with you. It shows what it will change
and asks first. Running it again starts nothing that is already running."""


def _lemons() -> Path:
    return Path.home() / "lemons"


def _plan(lemons: Path) -> str:
    return f"""This starts two Claude sessions you can switch between: an HQ, and one that sets lemonaid up with you.

It will:
  - add lemonaid's hooks to {install_hooks.settings_path()}, and update any already there
  - install lemonaid's skills for Claude
  - create {lemons}/hq and {lemons}/lemonaid-setup, and tell Claude you trust {lemons}
  - write two briefs in {store.briefs_dir()}
  - start the tmux sessions HQ and setup, with the mouse on in those two
  - show your inbox on the left and pin HQ to the top of it
  - for every session on this tmux server: put the inbox on a key if that key is free, and
    keep the inbox beside you as you switch, unless you have already chosen whether it does

It won't touch ~/.tmux.conf, your shell files, or Claude sessions you have open.
"""


def _ensure(starter: pair.Starter, lemons: Path, parent_id: str) -> starting.Found:
    """The starter's lemon, started unless it already runs or has run before."""
    found = starting.reopen(starter)
    if found and found.silent_window:
        raise starting.Failed(starting.silent_advice(starter, found))

    if found and not starting.startable(found):
        return found

    folder = lemons / starter.folder
    folder.mkdir(parents=True, exist_ok=True)
    if not trust.trusted(lemons, trust.config_file()):
        trust.grant(lemons, trust.config_file())
    with db.connect() as conn:
        brief = (
            found.brief
            if found
            else starting.write_brief(conn, starter, datetime.date.today(), parent_id)
        )
        attached.forget_pending(conn, brief)
    session = starting.start(load_config(), starter, folder, brief, parent_id)
    changes.mouse_on(starter, session)
    latest = starting.latest(starter)
    assert latest is not None
    return starting.Found(latest.brief, latest.lemon_id, latest.channel, session, True)


def _pin(brief: Path) -> bool:
    """Pin the lemon with *brief*, once its first hook has put it in the inbox."""
    deadline = time.monotonic() + _PIN_WAIT_SECONDS
    while time.monotonic() < deadline:
        with db.connect() as conn:
            if channel := starting.channel_of(conn, brief):
                pins.pin(conn, channel)
                return True

        time.sleep(0.2)
    return False


def _cmd(args: argparse.Namespace) -> None:
    if args.undo:
        print(*undo.run(), sep="\n")
        return

    if problems := list(ready.problems()):
        sys.exit("Nothing changed. First:\n" + "\n".join(f"  - {p}" for p in problems))

    lemons = _lemons()
    print(_plan(lemons))
    if not args.yes and input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
        sys.exit("Nothing changed.")

    changes.add_hooks()
    changes.add_skills()
    try:
        hq = _ensure(pair.HQ, lemons, "")
        setup = _ensure(pair.SETUP, lemons, hq.lemon_id)
    except (starting.Failed, OSError, ValueError, TimeoutError) as why:
        _log.warning("bootstrap stopped: %s", why)
        sys.exit(f"Stopped: {why}\nRun `lemonaid bootstrap` again to go on from here.")

    if stopped := [s.title for s, f in ((pair.HQ, hq), (pair.SETUP, setup)) if not f.running]:
        sys.exit(
            f"Not running now: {', '.join(stopped)}. `lemonaid attach` brings back lemons lost"
            " in a restart, with their conversations, and opens tmux."
        )

    if not _pin(hq.brief):
        print(f"{pair.HQ.title} hasn't reported in yet; it may be waiting at a question.")
    pressed = changes.bind_key()
    version = ready.tmux_version(
        subprocess.run(["tmux", "-V"], capture_output=True, text=True).stdout
    )
    if changes.show_inbox(setup.session, can_follow=version >= ready.FOLLOW_SINCE):
        print(
            "Your lemons are listed on the left. Click one to switch to it"
            + (
                f", or press {pressed}, then the arrows and Enter."
                if pressed
                else f", or press {keys.prefix()} then s for tmux's own list."
            )
        )
    else:
        print("The inbox didn't open. `lemonaid tmux scratch --ensure -v` inside tmux says why.")
    print(
        f"To leave tmux without stopping them, press {keys.prefix()} then d. To come back, even"
        " after you close the terminal or restart the computer, run:\n\n  lemonaid attach\n"
    )
    if args.no_attach:
        return

    verb = "switch-client" if os.environ.get("TMUX") else "attach-session"
    command.become([verb, "-t", f"={setup.session}"])


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "bootstrap",
        help="Start your first two lemons: an HQ, and one that sets lemonaid up with you",
        description=_DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--yes", action="store_true", help="don't ask before starting")
    parser.add_argument("--no-attach", action="store_true", help="leave you in this terminal")
    parser.add_argument(
        "--undo",
        action="store_true",
        help="stop both lemons and reverse the settings bootstrap changed; nothing else is closed",
    )
    parser.set_defaults(func=_cmd)
