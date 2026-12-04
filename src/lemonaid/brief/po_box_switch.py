"""`brief po-box`: a lemon's PO box toggle, with its card written or removed at once.

A lemon opens its own box, and lemonaid opens one for it when it sends PO box mail (so
the reply has somewhere to go) or when mail is held for it. The watcher keeps the card
in step after that.
"""

import argparse
import datetime
from pathlib import Path

from .. import po_box, po_box_config
from ..config import load_config
from ..inbox import db
from ..log import get_logger
from ..messages import store as mail
from . import command, flags, identity, store, verbs_cli

_log = get_logger("brief.po_box_switch")


def _set(path: Path, on: bool) -> str:
    """An error, or "" once the brief's toggle reads *on*."""
    if flags.is_on(path.read_text(encoding="utf-8"), po_box.enrollment.LABEL) == on:
        return ""

    return verbs_cli.edit(path, lambda brief: flags.with_flag(brief, po_box.enrollment.LABEL, on))


def _root(config: po_box_config.PoBoxConfig) -> Path | None:
    """The shared folder, when PO boxes are set up and it is there."""
    return config.root if config.root and config.owner and config.root.is_dir() else None


def reply_address(
    path: Path, lemon_id: str, config: po_box_config.PoBoxConfig, now: datetime.datetime
) -> str:
    """The sending lemon's PO box address, opening the box first; "" when it can't have one."""
    if _root(config) is None:
        return ""

    try:
        error = _set(path, True)
        card = (
            None
            if error
            else po_box.enrollment.sync(config, path, mail.mailbox_for_id(lemon_id), now)
        )
    except (OSError, UnicodeError, ValueError) as problem:
        error, card = str(problem), None
    if error:
        _log.warning("can't open a PO box for %s to reply to: %s", lemon_id, error)
    return card.address if card else ""


def keep(
    path: Path,
    local_mailbox: Path,
    config: po_box_config.PoBoxConfig,
    now: datetime.datetime,
) -> po_box.cards.Card | None:
    """The watcher's pass: open the box when mail is held for this lemon, then sync its card."""
    root = _root(config)
    if root and po_box.requests.waiting(root, config.owner, local_mailbox.name):
        try:
            error = _set(path, True)
        except (OSError, UnicodeError) as problem:
            error = str(problem)
        if error:
            _log.warning(
                "can't open a PO box for the mail held for %s: %s", local_mailbox.name, error
            )

    return po_box.enrollment.sync(config, path, local_mailbox, now)


def _switched(path: Path, on: bool) -> str:
    """An error, or "" once the toggle is set and the card matches it."""
    if error := _set(path, on):
        return error

    try:
        with db.connect() as conn:
            lemon_id = identity.ensure(conn, path)
        po_box.enrollment.sync(
            load_config().po_box,
            path,
            mail.mailbox_for_id(lemon_id),
            datetime.datetime.now(datetime.UTC),
        )
    except (ValueError, store.ChangedUnderneath) as problem:
        return str(problem)

    return ""


def _cmd_po_box(args: argparse.Namespace) -> None:
    path, error = command.own_brief(args)
    if path:
        error = _switched(path, not args.off)
    command.finish(args, {"path": str(path) if path else None}, error, str(path))


def add_parser(brief_subparsers: argparse._SubParsersAction) -> None:
    box = command.parser(
        brief_subparsers,
        "po-box",
        "Add `PO box: yes` to a lemon's brief and open its PO box, so lemons on other "
        "machines can write to it",
    )
    box.add_argument("--off", action="store_true", help="Remove the line; the box closes")
    box.set_defaults(func=_cmd_po_box)
