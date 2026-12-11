"""`tell owner/lemon`: send a message to the PO box of a lemon on someone else's machine."""

import datetime
import sys

from .. import po_box_config
from ..messages import receipts
from . import directory, inbox, requests


def is_address(target: str) -> bool:
    return "/" in target


def send(
    target: str, body: str, sender: str, reply_to: str, config: po_box_config.PoBoxConfig
) -> None:
    """Prints the message ID, or exits 1 with the reason it wasn't sent.

    A lemon with no PO box gets the message held as a request, which opens its box.
    """
    if config.root is None or not config.owner:
        print("PO boxes aren't set up: set [po-box] root and owner in config.toml", file=sys.stderr)
        raise SystemExit(1)

    if not config.root.is_dir():
        print(f"The PO box folder {config.root} isn't there; is it attached?", file=sys.stderr)
        raise SystemExit(1)

    now = datetime.datetime.now(datetime.UTC)
    sender = f"{config.owner}: {sender}"
    try:
        card = directory.find(config.root, target, now)
        path = inbox.send(card.inbox, body, sender, reply_to)
        note = f"sent to {card.address}'s PO box; its registration runs to {card.expires.isoformat(timespec='minutes')}"
    except directory.NoBox:
        try:
            path = requests.hold(config.root, target, body, sender, reply_to)
        except (ValueError, OSError) as error:
            print(error, file=sys.stderr)
            raise SystemExit(1) from None
        note = f"{target} has no PO box yet; your message is held for it, and its box opens when its watcher next runs"
    except (LookupError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None

    print(receipts.message_id(path))
    print(note, file=sys.stderr)
